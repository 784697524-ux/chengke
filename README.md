# 城客增长引擎官网

[打开城客官网](https://yingxu.art/chengke/) · [查看杭州发布检查](https://github.com/784697524-ux/chengke/actions/workflows/hangzhou.yml)

在任意电脑登录 GitHub，打开下表文件并从 `main` 新建分支。提交拉取请求，检查通过后合并。杭州在每轮结束约两分钟后再次检查版本，只有 `main` 与 `hz-tested` 指向同一提交才发布。请勿直接修改 `hz-tested`。

日常维护只改 [页面](本地生活AI获客系统官网.html)、[官网数据](city-growth-engine-data.json) 或 [网站素材](assets/)。发布程序会从 JSON 重新生成线上 JS 备用数据。页面路径使用相对地址，首页与原中文文件名均可访问。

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

更新 JSON 后如果需要双击预览，在本地执行 `python3 -IB scripts/test_site.py --prepare` 生成 JS 文件。网页通过 HTTP 访问时优先读取 JSON，浏览器直接打开本地文件时读取 JS。站内视频沿用 `assets/media/web/` 的相对路径，替换素材时检查文件名和大小写。

## 发布和回退

- [静态校验](scripts/test_site.py) 核对入口、数据、页面链接、图片、封面与视频结构。上传素材后保持文件路径与数据一致。
- 服务器只读取受检提交中的四个入口文件和 `assets/`。保留前一版，先在独立目录校验，再切换到新版本。网站和视频读取检查失败时回退。常规撤回请在 GitHub 使用 Revert 生成新提交，不要强推覆盖历史。
- [主机维护文件](ops/hangzhou/) 是运维参考，服务器只执行管理员单独安装的版本。更改这些文件、添加新的入口类型或改动域名需在主机单独审核。不要提交口令、登录凭据或用户记录。
- 旧 OSS、EMAS 和函数计算工作流仅保留手动入口，不会随推送触发。日常发布只使用杭州工作流。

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
