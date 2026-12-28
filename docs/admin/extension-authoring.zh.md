# 构建自己的扩展

使用已签名的内部软件包为此实例添加功能。商店和社区的访问权限默认均关闭。包含后端代码的扩展会在应用程序进程中运行。信任签署者之前，请先检查扩展的源代码及其请求的权限。

## 准备内部软件包

从[示例项目](https://github.com/TommasoChi/turbo-ea/tree/main/examples/extensions/local-hello)开始。请使用以 `local-` 开头的新标识符。后续更新时，请沿用此标识符和签名密钥。不要重命名已安装的软件包，也不要复用其他发布者的标识符。

在隔离的开发环境中，从仓库根目录运行以下命令。本示例使用 Python 3.12 和 `cryptography` 包。

```bash
python scripts/extension-tools/teax.py keygen
```

只需生成一次密钥对。请将私钥保存在仓库之外的安全文件中。在测试后端的 `EXTENSION_LOCAL_PUBLIC_KEYS` 中仅注册公钥。切勿在镜像、扩展包、屏幕截图或代码提交中包含私钥。

## 检查、构建和签名

将 `SIGNING_KEY_FILE` 设为私钥文件的路径。如果使用的是示例项目的副本，请相应调整源目录和输出文件名。

```bash
SRC=examples/extensions/local-hello
python scripts/extension-tools/teax.py lint "$SRC"
python -m pip wheel --no-deps -w "$SRC/wheels" "$SRC/backend"
python scripts/extension-tools/teax.py pack "$SRC" --key-file "$SIGNING_KEY_FILE" --out local-hello-1.0.0.teax
```

## 安装和测试

1. 在隔离的实例中打开**管理 → 扩展 → 已安装**。选择已签名的文件并检查预览内容。
2. 安装前请核对标识符、版本、权限以及对现有数据的更改。如果软件包包含后端代码，请仅重启测试后端。
3. 向测试角色授予 `ext.local-hello.view` 权限。分别在有此权限和无此权限的情况下检查页面。更新时，请确认现有设置和数据均保持完整。

有关清单、后端 SDK 1.23、UI SDK 1.48、API 桥接和故障排除的详细信息，请参阅[信任与安装](extensions.md#self-built-extensions)和[开发者参考](https://github.com/TommasoChi/turbo-ea/blob/main/scripts/extension-tools/AUTHORING.md)。

## 发布到社区库 {: #publishing-to-the-community-library }

发布是可选操作，与内部安装相互独立。版本获接受 48 小时后，公共库会提供该版本。管理员必须明确启用目录。数据包只能添加获准的数据。若要使用某个发布者的代码，必须单独将该发布者设为可信。请参阅[社区库](extensions.md#community-library)。

使用自己的密钥签署完整扩展。标识符 `local-<publisher>--<name>` 将包绑定到发布者。请操作员在 `EXTENSION_LOCAL_PUBLIC_KEYS` 中注册 `<publisher>=<key>`；如果启用了页面授权，也可通过独立渠道分享指纹。管理员在[信任发布者](extensions.md#trusting-a-publisher)之前会核对指纹。授权和安装需要分别决定。

如果签名验证失败，请检查 Community 配置、密钥和指纹。撤回可能阻止通过目录分发。移除信任会阻止使用该密钥进行新的安装和更新。后端重启时会再次验证签名，并保留无法加载的扩展的数据。
