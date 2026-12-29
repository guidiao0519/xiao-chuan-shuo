# 小传说·对决

改编自桌游《小传说》的像素风双人卡牌游戏。用桌面浏览器和电脑对战，每回合只有 **2 个行动点**，先攒够 **5 枚金币** 就能获胜。

![对战实机画面，左侧显示勇者的攻击效果，右侧是牌库和酒馆公开牌](docs/screenshots/battle.jpg)

**这手牌，你会怎么打？** 对手手里有两张皇室牌和一张魔物牌。你可以先让 Lv.4 勇者挑战那张魔物牌。如果对方的等级更低，你就能拿到一枚金币。等它落到对方场上，再用龙炎把它弃掉，只要它带有等级，就能再拿一枚。

## 开始第一局

选「游客试玩」，取个昵称，点击「开始新对局」。想先熟悉卡牌就选简单，想挑战勇者排行榜就选困难。两种难度都会记录完成的对局，只有困难模式计入排行榜。

![游戏大厅，可以开始新对局、查看勇者排行榜或阅读规则](docs/screenshots/lobby.jpg)

- **抽牌或出牌**　皇室和魔物主牌库共 39 张，酒馆另有 10 张。花 1 点抽一张未知牌，或者直接拿走一张酒馆公开牌。打出手牌通常也要花 1 点。
- **给下一步留位置**　每方场上最多 5 张牌。持续牌可以留在场上反复使用，但如果占满了位置，就无法再打出手牌。
- **留意对手的回合**　受到攻击时，手里的卫兵可以让攻击无效，再补抽一张牌。轮到自己时，别忘了检查场上的持续牌能否发动。

在「规则说明 → 卡牌图鉴」里可以按阵营浏览卡牌。对局中把鼠标移到牌上，也能查看完整效果。

![卡牌图鉴，左侧为铁匠的放置效果，右侧为皇室和魔物卡牌](docs/screenshots/cards.jpg)

游客可以直接升级为正式账号并保留战绩。当前版本不支持中途续局，离开的对局不计入战绩。

## 本地运行

准备好 Python 3.10 或 3.11、Node.js 18 及以上版本、npm 和已启动的 PostgreSQL。以下命令适用于 macOS 或 Linux，假设当前系统用户能通过本地套接字连接 PostgreSQL 并创建数据库。

```bash
git clone https://github.com/guidiao0519/xiao-chuan-shuo-public.git
cd xiao-chuan-shuo-public/app
```

> [!WARNING]
> 首次安装请使用独立的空数据库。初始化脚本包含历史账号迁移，缺少迁移标记时会清空已有的游戏账号、会话、战绩和访问记录。如果同名数据库已存在，请换一个新库名，并同步修改连接地址。

```bash
createdb xcs_demo && (
  export DATABASE_URL=postgresql:///xcs_demo
  ./install.sh && ./start.sh
)
```

安装脚本会创建 Python 虚拟环境、安装依赖、构建前端并初始化数据库。启动后在桌面浏览器打开 [本地游戏](http://127.0.0.1:8000/)。按 `Ctrl+C` 停止服务。

以后在 `app/` 目录启动已有实例只需执行以下命令。

```bash
DATABASE_URL=postgresql:///xcs_demo ./start.sh
```

## 开发与验证

[React + TypeScript 前端](app/frontend/src/) 负责战场、卡牌交互和动画。[FastAPI 后端](app/backend/app.py) 托管前端构建产物，由[规则引擎](app/backend/game/)处理洗牌、隐藏手牌、电脑决策和胜负结算。账号、对局和战绩保存在 PostgreSQL 中。

以下命令均在 `app/` 目录执行。

```bash
# 修改前端后重新构建，再刷新浏览器
npm --prefix frontend run build

# 运行后端测试
PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests -v

# 在服务运行时检查数据库连接
curl -fsS http://127.0.0.1:8000/health/ready
```

## 致谢

游戏玩法源自桌游《小传说》。抽牌、攻击、金币等音效来自 Kenney，详见[音效来源与 CC0 许可说明](app/frontend/src/assets/audio/LICENSE-KENNEY.txt)。这份许可仅适用于清单中列出的音效。
