import platform

system = platform.system().lower()
if system == "windows":
    import asyncio

    # WindowsSelectorEventLoopPolicy 只在 Windows 构建中存在，用 getattr 避免其他平台类型检查报错。
    windows_policy = getattr(asyncio, "WindowsSelectorEventLoopPolicy", None)
    if windows_policy is not None:
        asyncio.set_event_loop_policy(windows_policy())
