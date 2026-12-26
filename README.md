# RocoKingdom World - 数据自动更新

自动抓取洛克王国世界相关数据并生成 JSON 文件的脚本。

## 功能

- **果实数据抓取** - 从 wiki 抓取精灵果实图鉴数据
- **精灵数据抓取** - 从 wiki 抓取精灵图鉴数据（包含编号、名称、阶数、图片）
- **商人数据抓取** - 从 API 下载远行商人活动数据，生成 `live.json` 和 `raw.json`
- **前端页面** - 静态数据查询页面，支持精灵搜索、阶数筛选、异色筛选、果实浏览与远行商人信息查看

## 输出文件

| 文件 | 说明 |
|------|------|
| `fruits.json` | 精灵果实数据 |
| `pokemon.json` | 精灵图鉴数据 |
| `live.json` | 商人活动原始数据 |
| `raw.json` | 商人活动处理后数据（含时间戳和当前物品） |

## raw.json 数据结构

```json
{
  "sourceUrl": "来源链接",
  "fetchedAt": "获取时间",
  "timezone": "Asia/Shanghai",
  "status": "open/closed",
  "round": 3,
  "startedAtBeijing": "开始时间",
  "nextRefreshBeijing": "下次刷新时间",
  "durationHours": 4,
  "items": [
    {
      "name": "物品名称",
      "price": "价格",
      "priceRaw": "价格(raw)",
      "limit": "限购数量",
      "image": "图片链接",
      "category": "分类",
      "description": "描述",
      "rounds": [1, 3],
      "start_time": 1783296300000,
      "end_time": 1783310100000,
      "start_time_str": "2026-07-06 08:05:00",
      "end_time_str": "2026-07-06 11:55:00"
    }
  ],
  "current_items": [...]
}
```

## 轮次时间

| 轮次 | 时间（北京时间） |
|------|------------------|
| 第1轮 | 08:05 - 11:55 |
| 第2轮 | 12:05 - 15:55 |
| 第3轮 | 16:05 - 19:55 |
| 第4轮 | 20:05 - 23:55 |

## 使用方法

### 安装依赖

```bash
pip install -r requirements.txt
```

### 运行脚本

```bash
python api.py
```

### 预览前端页面

```bash
python -m http.server 8000
```

浏览器打开 `http://localhost:8000/` 即可查看。

## 前端页面（GitHub Pages）

仓库根目录提供了纯静态前端页面，直接读取同目录下的 JSON 数据：

- `index.html`：页面结构
- `styles.css`：页面样式
- `app.js`：数据加载与交互逻辑

发布方式：在 GitHub 仓库的 `Settings → Pages` 中选择 `Deploy from a branch`，分支选择 `main`、目录选择 `/ (root)`，保存后即可通过 GitHub Pages 访问。页面无需构建，数据更新后自动生效。

## GitHub Actions

项目配置了 GitHub Actions 自动更新工作流，每天北京时间 08:05、12:05、16:05、20:05 自动运行并提交更新。

工作流文件：`.github/workflows/update.yml`

## 目录结构

```
rocom-jsons-tool/
├── api.py              # 主脚本
├── index.html          # 前端页面
├── styles.css          # 前端样式
├── app.js              # 前端逻辑
├── requirements.txt    # Python 依赖
├── fruits.json         # 果实数据
├── pokemon.json        # 精灵数据
├── live.json           # 商人原始数据
├── raw.json            # 商人处理后数据
└── .github/
    └── workflows/
        └── update.yml  # 自动更新工作流
```

## 许可证

MIT
