# 更新日志

本文档记录了 Bald Spider 的重要变更。格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)。

## [Unreleased]

### 🐛 修复
- 修复 `DefaultHeader` 导致请求无限重新入队
- 修复 `Retry` / `ResponseFilter` 读取不存在的 `Response.status`
- 新增 `bald_spider.main`，修复测试无法收集
- 确保 `spider_opened` / `spider_closed` 在正确时机执行
- 修复异步回调返回值被静默丢弃、重定向后 `Response.url` 错位
- 修复取消/停机时的请求丢失、主循环阻塞与资源未关闭
- 修复 `Response.text` 非 UTF-8 解码、优先级方向、`Item` 字段继承
- 同优先级请求改为按入队顺序出队，旧请求不再被持续入队的新请求压住
- `REQUEST_TIMEOUT` 支持小数；此前小于 1 的值被截断为 0（httpx 立即超时，aiohttp 不超时）
- `get_logger` 每次调用都应用传入的级别，不再返回被其他级别改写过的缓存 logger
- `Item` 字段与 `keys` / `items` 等映射方法同名时，`dict(item)` 与日志输出不再抛异常
- `DecodeError` 消息不再包含整个响应体
- 下载器不再触发 httpx `data=` 与 aiohttp `verify_ssl` 的弃用警告
- 修复 HTTPX 下载器同时设置 `cookie` 字典与 `Cookie` 头时 cookie 字典被丢弃的问题，并消除对应的弃用警告
- `RETRY_HTTP_CODES` / `IGNORE_HTTP_CODES` / `ALLOWED_CODES` 写成 `"500,503"` 时先转为整数再比较，此前重试与放行配置会静默失效
- `RETRY_EXCEPTIONS` 支持 `"ConnectionResetError"` 与 `"模块.ClassName"` 字符串，此前非类型条目会让 `isinstance` 抛出 `TypeError`
- `DefaultHeader` 按大小写不敏感方式判断已有请求头，不再同时发出 `user-agent` 与 `User-Agent`
- `RANDOM_RANGE` 支持 `"0.5, 1.5"` 形式，长度或格式错误时抛出 `NotConfigured`
- `Response.json()` 统一抛出标准 `json.JSONDecodeError` 并在消息中带上 URL
- HTTPX 下载器忽略环境代理变量，与 aiohttp 下载器保持一致
- 周期统计日志在统计被重置后不再打印负速率
- aiohttp 下载器在 body 读取超时/取消时关闭 `ClientResponse`，修复连接槽泄漏（多次超时后连接池耗尽会让后续请求永久挂起）
- 两个下载器的连接池上限跟随 `CONCURRENCY`，修复默认 100 上限静默截断更高并发的问题
- `Response.text` 支持带引号的 `charset="gbk"` 写法
- `DownloadDelay` 只在启用随机波动时校验 `RANDOM_RANGE`，并拒绝负的延迟与范围
- `CrawlerProcess.start()` 结束后移除本批次的任务和爬虫，避免复用时重放之前的异常
- 取消启动钩子时关闭尚未消费的 `start_requests` 协程；取消信号量等待时归还已取得但尚未移交的许可
- 回调返回空 `Item`、空字典或 `False` 等无效值时记录 `TransformTypeError`，不再静默跳过
- `Response.text` 回退解码时只读取独立的 `charset` 参数，不再误匹配其他参数名或引号内的文本
- `process_exception` 抛出 `IgnoreRequest` 时正常触发忽略事件，不重复计数
- `SettingsManager` 实例之间不再共享内置默认列表和字典
- 禁止通过 `item.values = ...` 覆盖映射方法，字段仍可通过 `item["values"]` 赋值

### 🚀 改进
- 新增请求去重：默认按 `method + url + body` 生成指纹（`MemoryDupeFilter`），命中的请求计入 `dupefilter/filtered` 并跳过调度；`DUPEFILTER_ENABLED` / `DUPEFILTER_CLASS` 可配置
- `Request` 新增 `dont_filter` 参数；`Retry` 自动绕过重试请求的去重，避免重试被自身过滤
- HTTPX 下载器只构建一次 `SSLContext`，一次性 client 的创建耗时由约 10ms 降到约 1ms
- INFO 日志关闭时不再为每个 Item 执行 `pformat`
- 新增 `tests/test_downloaders.py`，用本机临时 HTTP 服务器覆盖两个内置下载器的真实请求路径
- 统一 black 行宽为 120（与 VS Code 配置一致）并格式化全仓库
- 移除未使用的 `requests` 依赖
- README 补充 `DOWNLOAD_DELAY` 按并发槽生效的说明
- 支持异步生成器形式的 `start_requests` 与事件订阅
- HTTPX 下载器复用连接、跟随重定向并支持关闭
- 调度队列支持上限，为生产者提供背压（`SCHEDULER_QUEUE_SIZE`）
- 中间件 `process_exception` 语义收紧：仅 `True` 表示已处理
- 可中断信号量，`Ctrl+C` 可及时退出
- 新增多项回归测试（覆盖引擎退出、取消、背压、中间件语义等）
- 新增 GitHub Actions CI：在 Python 3.11 / 3.12 / 3.13 矩阵上运行 black、ruff、mypy 与 pytest + coverage
- 引入 ruff、mypy、pytest-cov、pre-commit，并统一分支覆盖率门槛（84%）
- 补全打包元数据（license、authors、classifiers、urls）；版本号改为从 `bald_spider/__init__.py` 单一来源读取，并新增 `py.typed`
- 新增 `SettingsManager`、`utils.project` 与 `ResponseCodeStats` 的测试，提升相关模块覆盖率
- 清理全仓库 ruff / mypy 问题（导入排序、现代类型注解、异常链、无用导入等）

## [0.1.0] - 2024-11-24

### 🎉 首次发布

#### ✨ 新增
- 基础异步架构设计
- 核心组件：Engine、Scheduler、Downloader、TaskManager
- 请求和响应数据结构
- 配置管理系统
- 爬虫基类和生命周期管理
- 并发控制机制
- 优先级队列支持
- 完整的项目文档

#### 🔧 架构特性
- 基于 asyncio 的异步编程模型
- 模块化设计，组件职责清晰
- 生成器模式支持内存友好的数据处理
- 信号量控制并发请求数量
- 优先级队列支持重要请求优先处理

#### 🛠️ 开发工具
- 使用 uv 进行现代 Python 包管理
- pytest 测试框架
- black 代码格式化
- 完整的 pyproject.toml 配置

#### 📚 文档
- 完善的 README.md 包含快速开始指南
- 架构文档详细说明系统设计
- 开发指南提供贡献规范
- 技术栈文档记录设计决策
- 项目概述展示发展路线图

#### 🧪 示例
- 百度爬虫示例展示框架使用方法
- 多爬虫项目示例
- 异步并发处理演示

### 📝 备注
这是一个早期版本，主要展示了框架的核心架构和基础功能。建议开发者在生产环境中使用时进行充分测试。

## [未来版本计划]

### 0.2.0 版本（规划中）
- 集成真实的 HTTP 客户端（httpx/aiohttp）
- 实现请求去重机制
- 添加中间件系统
- 完善错误处理和重试机制
- 增强测试覆盖率

### 1.0.0 版本（规划中）
- 稳定的 API 接口
- 完整的中间件和管道系统
- 多种存储后端支持
- 分布式爬虫支持
- Web 管理界面

---

## 版本命名规范

我们遵循语义化版本控制 (Semantic Versioning)：

- **主版本号**：当你做了不兼容的 API 修改
- **次版本号**：当你做了向下兼容的功能性新增
- **修订号**：当你做了向下兼容的问题修正

## 变更分类

- 🎉 **新增**：新功能
- 🔧 **改进**：现有功能的改进
- 🐛 **修复**：修复 bug
- 📚 **文档**：文档变更
- 🧪 **测试**：测试相关
- 🎨 **重构**：代码重构
- ⚡ **性能**：性能改进
- 🔒 **安全**：安全相关