# Team Run Scripts

这个文件夹是给队友用的快捷入口。先安装 MySQL Server 和 Python 3.10 或 3.11，然后在项目根目录复制 `.env.example` 为 `.env`，填写自己的 MySQL 密码。

## macOS / Linux

在项目根目录打开 Terminal：

```bash
./run_scripts/mac_check_env.sh
./run_scripts/mac_setup_db.sh
./run_scripts/mac_run_web.sh
```

## Windows

在项目根目录双击运行，或在 PowerShell/CMD 里运行：

```bat
run_scripts\windows_check_env.bat
run_scripts\windows_setup_db.bat
run_scripts\windows_run_web.bat
```

`setup_db` 会重新创建并导入 `bilibili_dbms` 数据库，只需要第一次配置时运行。以后平时启动网站，直接运行 `run_web`。

网站默认地址：

```text
http://127.0.0.1:5001
```
