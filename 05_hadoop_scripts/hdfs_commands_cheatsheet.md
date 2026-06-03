# HDFS 常用命令备忘录

### 1. ls (列出目录或文件)
- **语法**: `hdfs dfs -ls <路径>`
- **例子**: `docker exec namenode hdfs dfs -ls /bilibili/`
- **解释**: 用于列出指定路径下的文件和目录信息，类似于 Linux 的 `ls` 命令。通过这个命令可以看到文件的权限、所有者、大小和修改时间等详细属性。

### 2. mkdir (创建目录)
- **语法**: `hdfs dfs -mkdir [-p] <路径>`
- **例子**: `docker exec namenode hdfs dfs -mkdir -p /bilibili/output`
- **解释**: 用于在 HDFS 中创建一个新的目录。加上 `-p` 参数可以自动创建多级父目录，如果父目录已经存在也不会报错，非常适合脚本自动化。

### 3. put (上传文件)
- **语法**: `hdfs dfs -put [-f] <本地路径> <HDFS路径>`
- **例子**: `docker exec namenode hdfs dfs -put -f /data/bilibili_old.txt /bilibili/`
- **解释**: 将本地文件系统（这里是 Namenode 容器内部）的文件上传复制到 HDFS 集群中。使用 `-f` 参数可以强制覆盖目标路径中已经存在的同名文件。

### 4. get (下载文件)
- **语法**: `hdfs dfs -get <HDFS路径> <本地路径>`
- **例子**: `docker exec namenode hdfs dfs -get /bilibili/output/part-00000 /data/`
- **解释**: 将 HDFS 集群中的文件下载复制到本地文件系统。这在我们需要将 Spark 或 MapReduce 处理完成的结果文件导出到本地查看时非常常用。

### 5. cat (查看文件内容)
- **语法**: `hdfs dfs -cat <HDFS文件路径>`
- **例子**: `docker exec namenode hdfs dfs -cat /bilibili/bilibili_old.txt | head -5`
- **解释**: 用于在终端中直接输出文件的全部内容。由于大数据文件通常体积庞大，我们一般会配合管道符和 `head`、`tail` 命令一起使用，来简单预览文件的前几行数据。

### 6. rm (删除文件或目录)
- **语法**: `hdfs dfs -rm [-r] <路径>`
- **例子**: `docker exec namenode hdfs dfs -rm -r /bilibili/output`
- **解释**: 用于删除 HDFS 中的文件或目录。如果是需要删除一个非空的目录及其内部所有的子文件和文件夹，必须加上 `-r`（递归删除）参数。

### 7. du (查看磁盘使用情况)
- **语法**: `hdfs dfs -du [-s] [-h] <路径>`
- **例子**: `docker exec namenode hdfs dfs -du -h /bilibili/`
- **解释**: 用于显示指定路径下每个文件或目录所占用的存储空间大小。加上 `-h` 参数会以人类易读的格式（如 MB、GB）显示大小，更加直观方便。

### 8. count (统计文件和目录数量)
- **语法**: `hdfs dfs -count <路径>`
- **例子**: `docker exec namenode hdfs dfs -count /bilibili/`
- **解释**: 统计指定路径下的目录个数、文件个数以及文件占据的总字节大小。输出结果包含多列统计数据，有助于快速了解某个数据集的整体规模结构。

---

### 附：HDFS Web UI 访问地址
**地址**: [http://localhost:9870](http://localhost:9870)

**在这里能看到什么**:
1. **Overview (概览)**: 可以看到整个 Hadoop 集群的健康状况、启动时间、版本号以及总的存储容量和已用容量。
2. **Datanodes (数据节点)**: 列出当前所有存活的数据节点（DataNode）数量，以及每一个节点的单独容量、使用率和最后联系时间。
3. **Utilities -> Browse the file system (文件系统浏览)**: 提供了一个直观的网页图形化界面，让你能在浏览器中像使用文件管理器一样浏览 HDFS 上的目录和文件，可以查看文件列表、权限、分块（Block）信息，并且支持直接点击下载文件。
