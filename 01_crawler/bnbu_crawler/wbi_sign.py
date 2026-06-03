"""
wbi_sign.py — B 站 WBI 签名工具模块
=====================================
B 站自 2023 年 3 月起对搜索、用户投稿列表等接口引入 WBI 风控签名机制。
每次请求必须在 URL query 中携带两个额外参数：
  - wts   : 当前 Unix 时间戳（秒级整数）
  - w_rid : 对所有参数做 MD5 后得到的 32 位十六进制签名

若缺少这两个参数，接口会返回 HTTP -412（Request Rejected），
爬虫直接无法拿到数据。本模块封装了完整的签名流程与 key 获取逻辑。
"""

import functools      # 用于 reduce，把索引表"折叠"成乱序字符串
import hashlib        # 计算 MD5 签名
import time           # 获取当前时间戳
import urllib.parse   # 把参数 dict 序列化成 query string
import requests       # HTTP 请求库

# ─────────────────────────────────────────────────────────────────────────────
# MIXIN_KEY_ENC_TAB：64 位索引乱序表
# ─────────────────────────────────────────────────────────────────────────────
# 原理：
#   B 站后端在颁发 img_key 和 sub_key 时，并不直接把"真正的混淆密钥"给你，
#   而是要求客户端把 (img_key + sub_key) 这 64 个字符按照这张乱序索引表
#   重新排列一遍，取前 32 位作为最终的 mixin_key（即签名盐）。
#
#   这张表是从 B 站前端 JavaScript 源码逆向工程得到的固定常量，
#   其作用类似于"置换密码（Permutation Cipher）"中的密钥表：
#     - 表里的每个数字 i 表示"取原字符串第 i 个字符放到新位置"
#     - 最终只取打乱后的前 32 个字符，进一步增加猜测难度
#
#   ⚠️  注意：如果 B 站某天在前端更新了这张表，签名将完全失效，
#   需要重新抓包 / 逆向最新 JS 才能恢复正常工作。
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
    33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
    61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
    36, 20, 34, 44, 52
]


def get_mixin_key(orig: str) -> str:
    """
    根据乱序表把 (img_key + sub_key) 打乱，取前 32 位作为签名盐（mixin_key）。

    参数：
        orig: img_key + sub_key 的拼接字符串，长度通常为 64 字符

    返回：
        长度为 32 的乱序子串，即最终用于 MD5 的签名盐

    实现细节：
        functools.reduce 在此充当"按位取字符"的累加器：
          - 初始值为空字符串 ''
          - 每次迭代：s += orig[i]，其中 i 来自 MIXIN_KEY_ENC_TAB
          - 最终 reduce 结束后得到完整的 64 位乱序串，再切片取前 32 位
        等价于：''.join(orig[i] for i in MIXIN_KEY_ENC_TAB)[:32]
    """
    return functools.reduce(
        lambda s, i: s + orig[i],   # 累加器：把 orig 按索引拼接
        MIXIN_KEY_ENC_TAB,          # 迭代元素：乱序索引列表
        ''                          # 初始值：空字符串
    )[:32]                          # 只取前 32 位


def enc_wbi(params: dict, img_key: str, sub_key: str) -> dict:
    """
    对请求参数字典执行完整的 WBI 签名，返回带 w_rid 和 wts 的新参数字典。

    签名步骤（严格按照 B 站前端逻辑）：
        Step 1. 生成 mixin_key
                把 img_key + sub_key 按乱序表打乱，取前 32 位作为签名盐。

        Step 2. 注入 wts（时间戳）
                wts = 当前 Unix 时间戳（秒级整数）。
                B 站服务端会校验 wts 是否在合理时间窗口内，防止重放攻击。

        Step 3. 参数 key 按字典序升序排列
                所有参数（含 wts）必须按 key 的字典序排序后再拼接，
                否则生成的 query string 与服务端预期不符，签名验证失败。

        Step 4. 过滤特殊字符
                B 站前端在 urlencode 前，会把参数 value 中的
                  !'()* 这五个字符删掉再参与签名。
                原因：不同 URL 编码实现对这些字符的处理不一致，
                过滤掉可以避免客户端与服务端签名不匹配的问题。

        Step 5. urlencode 得到待签名字符串
                使用标准 URL 编码将排序、过滤后的参数序列化成 query string，
                如：keyword=Python&mid=123456&wts=1700000000

        Step 6. 计算 MD5
                将 query string 与 mixin_key 直接拼接（无分隔符），
                对整体做 MD5，得到 32 位小写十六进制字符串，即 w_rid。
                公式：w_rid = md5( query_string + mixin_key )

        Step 7. 把 w_rid 追加进参数字典并返回
                注意：w_rid 不参与签名计算，只是最终附加到请求参数里。

    参数：
        params   : 原始请求参数（不含 wts / w_rid）
        img_key  : 从 nav 接口获取的图片 key（文件名去扩展名）
        sub_key  : 从 nav 接口获取的副 key（文件名去扩展名）

    返回：
        包含 wts 和 w_rid 的完整签名参数字典
    """
    # Step 1: 生成签名盐
    mixin_key = get_mixin_key(img_key + sub_key)

    # Step 2: 注入当前时间戳（取整秒）
    params['wts'] = round(time.time())

    # Step 3: 按 key 字典序升序排列
    params = dict(sorted(params.items()))

    # Step 4: 过滤参数值中的特殊字符 !'()*
    # B 站前端签名时会移除这些字符，爬虫必须同步执行相同操作，才能通过服务端校验
    params = {
        k: ''.join(c for c in str(v) if c not in "!'()*")
        for k, v in params.items()
    }

    # Step 5: 序列化参数为 URL query string
    query = urllib.parse.urlencode(params)

    # Step 6: MD5(query_string + mixin_key) → w_rid
    params['w_rid'] = hashlib.md5(
        (query + mixin_key).encode()   # 拼接后编码为 bytes，再求 MD5
    ).hexdigest()                      # 返回 32 位小写十六进制字符串

    # Step 7: 返回带签名的完整参数字典
    return params


def get_wbi_keys(session: requests.Session) -> tuple[str, str]:
    """
    通过 B 站 nav 接口获取最新的 img_key 和 sub_key。

    B 站把这两个 key 藏在图片 URL 里（如 https://.../xxx.png），
    实际上文件名（去掉扩展名）就是 key 本身，这是一种轻度混淆手段。
    key 每天轮换一次，每次爬取前需要调用此接口（或使用缓存）。

    参数：
        session: 带有 buvid3 cookie 的 requests.Session，
                 未登录状态下 nav 接口也会返回 wbi_img 字段。

    返回：
        (img_key, sub_key) 元组，均为不含扩展名的纯 key 字符串
    """
    resp = session.get(
        'https://api.bilibili.com/x/web-interface/nav',
        headers={
            # 携带真实 UA，避免被服务端识别为爬虫直接拦截
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                         'AppleWebKit/537.36 (KHTML, like Gecko) '
                         'Chrome/120.0 Safari/537.36',
            # Referer 是 B 站服务端校验来源的重要字段，缺少会触发反爬
            'Referer': 'https://www.bilibili.com/'
        },
        timeout=10
    )
    # 解析响应中的 wbi_img 字段
    data = resp.json()['data']['wbi_img']

    # img_url 形如 "https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077d.png"
    # rsplit('/', 1)[1] → "7cd084941338484aae1ad9425b84077d.png"
    # split('.')[0]     → "7cd084941338484aae1ad9425b84077d"（即 img_key）
    img_key = data['img_url'].rsplit('/', 1)[1].split('.')[0]
    sub_key = data['sub_url'].rsplit('/', 1)[1].split('.')[0]

    return img_key, sub_key


class WbiSigner:
    """
    WBI 签名封装类：统一管理 HTTP Session 和 key 缓存。

    设计目标：
      - 复用同一个 Session，保留 B 站颁发的 buvid3 等 Cookie，
        避免每次请求都被识别为"新用户"而触发额外的风控。
      - 对 img_key / sub_key 做本地缓存（6 小时有效），
        减少对 nav 接口的频繁请求（B 站 key 每天才轮换一次）。
      - 对外暴露简洁的 sign() 和 get() 接口，调用方无需关心签名细节。

    典型用法：
        signer = WbiSigner()
        resp = signer.get(
            'https://api.bilibili.com/x/space/wbi/arc/search',
            params={'mid': 12345678, 'pn': 1, 'ps': 30}
        )
        videos = resp.json()
    """

    # ── 完整 Chrome UA，B 站服务端会按 UA 决定下发哪些 Cookie ──
    _UA = (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    )
    _HEADERS = {
        'User-Agent': _UA,
        'Referer':    'https://www.bilibili.com/',
        'Origin':     'https://www.bilibili.com',
    }

    def __init__(self):
        # 创建全局 Session，后续所有请求共享 Cookie 和连接池
        self.session = requests.Session()
        self.session.headers.update(self._HEADERS)

        # Step1: 访问主页，触发服务端下发 buvid3 / b_nut 等基础 Cookie
        self.session.get('https://www.bilibili.com/', timeout=10)

        # Step2: 调用 fingerprint 接口获取 buvid4
        # B 站搜索接口需要 buvid4 才不返回 v_voucher（人机验证凭证）
        try:
            fp_resp = self.session.get(
                'https://api.bilibili.com/x/frontend/finger/spi',
                timeout=10
            )
            fp_data = fp_resp.json().get('data', {})
            buvid4 = fp_data.get('b_4', '')
            if buvid4:
                self.session.cookies.set('buvid4', buvid4, domain='.bilibili.com')
        except Exception:
            pass  # 获取失败不影响其他功能，静默跳过

        # 私有缓存变量：img_key、sub_key 和上次拉取时间
        self._img_key = None
        self._sub_key = None
        self._key_fetched_at = 0   # Unix 时间戳，初始为 0 表示"从未获取过"


    def get_keys(self) -> tuple[str, str]:
        """
        获取有效的 img_key 和 sub_key（带 6 小时本地缓存）。

        策略：
          - 若距上次拉取不超过 6 小时，直接返回缓存的 key，避免浪费请求配额。
          - 若超过 6 小时（或首次调用），重新请求 nav 接口并刷新缓存。
        B 站 key 实际每天才换一次，6 小时是一个保守的安全阈值。
        """
        if time.time() - self._key_fetched_at > 6 * 3600:
            # 缓存过期或尚未初始化，重新从 nav 接口拉取
            self._img_key, self._sub_key = get_wbi_keys(self.session)
            self._key_fetched_at = time.time()   # 更新缓存时间戳
        return self._img_key, self._sub_key

    def sign(self, params: dict) -> dict:
        """
        对参数字典执行 WBI 签名，返回带 wts 和 w_rid 的新字典。

        参数：
            params: 原始请求参数（会被复制一份，原字典不被修改）

        返回：
            签名后的完整参数字典
        """
        img_key, sub_key = self.get_keys()
        # 传入 dict(params) 是为了避免修改调用方的原始参数字典
        return enc_wbi(dict(params), img_key, sub_key)

    def get(self, url: str, params: dict, **kwargs) -> requests.Response:
        """
        发送带 WBI 签名的 GET 请求。

        本方法在内部自动完成签名，调用方只需传入"原始参数"即可，
        无需手动添加 wts 和 w_rid，也无需关心 key 的获取与缓存。

        参数：
            url    : 目标 API 的完整 URL
            params : 原始请求参数字典（不含签名字段）
            **kwargs: 其他透传给 requests.Session.get() 的参数
                      （如 timeout、proxies 等）
                      若传入 headers，会与默认 headers 合并，
                      调用方的 headers 优先级更高（会覆盖默认值）。

        返回：
            requests.Response 对象
        """
        # 对原始参数执行签名，得到含 wts + w_rid 的完整参数
        signed = self.sign(params)

        # 构造默认请求头：UA 和 Referer 是 B 站服务端校验的关键字段
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                         'AppleWebKit/537.36 Chrome/120.0',
            'Referer': 'https://www.bilibili.com/',
            'Origin': 'https://www.bilibili.com'
        }
        # 合并调用方传入的自定义 headers（自定义值可覆盖默认值）
        headers.update(kwargs.pop('headers', {}))

        return self.session.get(url, params=signed, headers=headers, **kwargs)
