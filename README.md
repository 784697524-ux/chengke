# 城客增长引擎官网

城客产品介绍、客户案例、演示视频、产品功能和报价由本仓库统一维护。日常编辑从 `main` 建分支，提交拉取请求，检查页面后合并。

## 编辑入口

| 想改的内容 | 位置 |
|---|---|
| 官网入口与跳转 | [index.html](index.html) |
| 页面结构、样式、导航和视频播放器 | [本地生活AI获客系统官网.html](本地生活AI获客系统官网.html) |
| 产品文案、案例、价格、联系方式及媒体相对路径 | [city-growth-engine-data.json](city-growth-engine-data.json) |
| 双击网页预览时读取的同一份数据 | [city-growth-engine-data.js](city-growth-engine-data.js) |
| 标志和品牌图形 | [assets/brand](assets/brand) |
| 视频和展示图片 | [assets/media](assets/media) |
| 视频封面 | [assets/thumbs](assets/thumbs) |

修改 JSON 后，同步更新 JS 中的 `window.CITY_GROWTH_ENGINE_DATA` 对象。网页通过 HTTP 访问时优先读取 JSON，浏览器直接打开本地文件时读取 JS。站内视频沿用 `assets/media/web/` 的相对路径，替换素材时检查文件名和大小写。

## 本地预览

在仓库根目录执行以下命令，再打开 [本地预览](http://127.0.0.1:8765/)。停止预览可按 Ctrl+C。

```sh
python3 -m http.server 8765 --bind 127.0.0.1
```

检查首页跳转、手机排版、视频播放、客户案例和联系方式。不要把云账号密钥、临时签名链接、私人照片、客户资料或服务器配置提交到仓库。

## 发布前核对

可在仓库根目录运行以下只读检查，确认两份网页数据相同，并确认 8 个视频和封面在站内路径中存在。

```sh
python3 - <<'PY'
from pathlib import Path
import json
data = json.loads(Path("city-growth-engine-data.json").read_text(encoding="utf-8"))
script = Path("city-growth-engine-data.js").read_text(encoding="utf-8")
assert script.startswith("window.CITY_GROWTH_ENGINE_DATA = ")
assert json.loads(script.split("=", 1)[1].strip().removesuffix(";")) == data
videos = [data["heroVideo"], *data["videos"]]
assert len({item["file"] for item in videos}) == 8
for item in videos:
    for field in ("file", "thumb"):
        path = Path(item[field])
        assert path.is_file() and path.stat().st_size > 0, path
print("数据一致，视频与封面齐全")
PY
```

发布内容包括两个 HTML 入口、两份数据文件和完整的 `assets/`。其中 `assets/media/web/` 含 MP4 和 M4V 两种格式。不要将整个仓库作为网页根目录。

[历史工作流](.github/workflows/) 包含 OSS、EMAS 和函数计算三种部署方案。每次修改发布方式前都要检查触发条件、部署目标及媒体路径，避免向旧目标重复发布。线上验收需要重新打开实际网站，核对正文、视频和封面。历史执行成功记录仅反映当次操作。
