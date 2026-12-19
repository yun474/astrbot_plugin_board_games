<div align="center">

<img src="logo.png" width="148" alt="棋类对战" />

# ♟️ 棋类对战

**不用小程序，不用记坐标，点点按钮就在群里杀一盘。**

✨ [AstrBot](https://github.com/AstrBotDevs/AstrBot) · QQ 官方机器人 · 中国象棋 / 国际象棋 ✨

[![版本 0.1.1](https://img.shields.io/badge/版本-0.1.1-cba6f7.svg)](CHANGELOG.md)
[![AstrBot 4.26.0+](https://img.shields.io/badge/AstrBot-4.26.0%2B-f2cd94.svg)](https://github.com/AstrBotDevs/AstrBot)
[![平台 QQ 官方机器人](https://img.shields.io/badge/平台-QQ%20官方机器人-89b4fa.svg)](https://bot.q.qq.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-a3be8c.svg)](LICENSE)
[![作者 yun474](https://img.shields.io/badge/作者-yun474-f5b7c7.svg)](https://github.com/yun474)

[功能亮点](#features) · [效果预览](#preview) · [安装使用](#usage) · [怎么下棋](#play) · [配置](#settings) · [常见问题](#faq)

</div>

---

<a id="features"></a>

## ✨ 有什么好玩的

- 🔘 **按钮就是棋盘**：一格一个按钮，先点棋子，再点落点，在同一张棋盘上就能走完一步。
- 🧩 **过河拼整盘**：选中能过河的棋子，自动把另外半边也发出来，上下拼成一张完整的棋盘。
- 🧹 **不刷屏**：走完一步自动撤回旧棋盘，群里只留最新的一张。
- 🛡️ **不怕捣乱**：只有轮到的人能走子，手抖连点也只算一次。
- ⏱️ **不怕拖延**：每步限时，超时自动换对方走。
- 📜 **规则齐全**：长将、困毙、王车易位、吃过路兵、升变、三次重复都会自动判定。
- 💾 **重启不丢棋**：机器人重启后接着下；离线太久会停表，不会白白判负。

<a id="preview"></a>

## 🎨 效果预览

<table>
  <tr>
    <th>🔴 中国象棋</th>
    <th>⚪ 国际象棋</th>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/xiangqi.png" width="360" alt="中国象棋棋盘消息" /></td>
    <td valign="top"><img src="docs/images/chess.png" width="360" alt="国际象棋棋盘消息" /></td>
  </tr>
  <tr>
    <th colspan="2">🧩 选中能过河的车，两块按钮拼成整盘</th>
  </tr>
  <tr>
    <td colspan="2" align="center"><img src="docs/images/full-board.png" width="360" alt="选中车后拼成整盘，能走的格子亮起" /></td>
  </tr>
</table>

<div align="center"><sub>棋盘与按钮布局的示意图，按钮的实际样式随 QQ 主题变化</sub></div>

<a id="usage"></a>

## 🚀 安装与使用

在 AstrBot 插件管理中用仓库地址安装：

```text
https://github.com/yun474/astrbot_plugin_board_games
```

需要 **AstrBot 4.26.0+**，以及开通了 **Markdown** 和 **消息按钮** 权限的 QQ 官方机器人。

> [!IMPORTANT]
> 首次安装后要让按钮回调生效：WebSocket 模式请**重载一次 QQ 平台**；Webhook 模式请在 QQ 开放平台订阅 `INTERACTION_CREATE` 事件。

在群里 @机器人 发送：

| 指令 | 用途 |
| --- | --- |
| `/开始下棋 象棋` | 开一局中国象棋 |
| `/开始下棋 国际象棋` | 开一局国际象棋，也可以写 `国象` |
| `/开始下棋` | 不写类型时，弹出棋种菜单 |
| `/翻页` | 显示另外半个棋盘的按钮，用来选已经过河的棋子 |
| `/求和` | 请求和棋，对方同意（或也发 `/求和`）才算；走子后作废，每人每回合限一次 |
| `/棋局` | 棋盘被聊天刷上去时，重新发一张 |
| `/认输` | 认输；还在等人时，发起人可用它取消房间 |
| `/战绩` | 查看自己在本群的胜 / 和 / 负 |
| `/下棋帮助` | 帮助菜单，里面的指令都能直接点 |
| `/结束棋局` | AstrBot 管理员强制结束，不记战绩 |

<a id="play"></a>

## 🎮 怎么下棋

1. **开局**：发送 `/开始下棋 象棋`，等群友点「加入对局」，随机分配先后手。
2. **选子**：点**蓝框**的棋子。
3. **落子**：在同一张棋盘上点要去的格子。新棋盘会 @ 对方，轮到对方走。

- **过河**：选中的棋子能走到另外半边时，会自动发出另外半边的按钮，拼成整盘，这时能走的格子会标成 `◎`。新旧按钮都能点。
- **换一枚棋子**：直接点另一枚自己的棋子。
- **选已经过河的棋子**：点消息里的蓝字「翻页」再发送，就能看到另外半边。
- **点错了**：选中的棋子走不到那一格时，会告诉你它能去哪。QQ 按钮发出后改不了样子，所以在原棋盘上选子不会变色。
- **求和、认输**：同样是消息里的蓝字，点一下会填进输入框，按发送才生效。

<details>
<summary><b>⏱️ 限时规则</b></summary>

<br>

- 每步默认 90 秒，超时会跳过这一步，换对方走。
- 被将军时超时，或同一人连续两次轮到自己都超时，直接判负。
- 上限是 95 秒：QQ 只允许机器人在几分钟内回复，再长的话，双方都离开时结算消息就发不出去了。
- 机器人离线超过约 5 分钟时，或者棋盘因网络问题没发出来时，对局会暂停计时；点棋盘或发送 `/棋局` 继续。

</details>

<details>
<summary><b>📜 胜负与和棋</b></summary>

<br>

| 棋种 | 判负 | 判和 |
| --- | --- | --- |
| 中国象棋 | 将死、困毙、长将 | 重复局面、双方长将、60 回合无吃子 |
| 国际象棋 | 将死 | 逼和、三次重复、五十步、子力不足 |

- 双方都可以随时认输，也可以协商和棋。
- 象棋长将采用简化规则：同一局面第三次出现时，最近一轮里只有一方步步将军，判该方负。
- 没有悔棋，落子无悔。

</details>

<a id="settings"></a>

## ⚙️ 配置

| 配置项 | 默认值 | 说明 |
| --- | :---: | --- |
| `move_timeout` | `90` | 每步限时，30～95 秒 |
| `join_timeout` | `110` | 等待对手加入的时限，30～110 秒 |
| `image_width` | `300` | 棋盘图显示宽度，150～600 px，调小可以让消息更矮 |
| `max_active_rooms` | `30` | 所有群同时进行的对局上限 |
| `allow_self_play` | 关闭 | 允许自己和自己下，调试用，不计战绩 |

<a id="faq"></a>

## 💡 常见问题

<details>
<summary><b>点按钮没反应？</b></summary>

<br>

- 刚装好插件：WebSocket 重载一次 QQ 平台，Webhook 检查是否订阅了 `INTERACTION_CREATE`。
- 点的是旧棋盘：走完一步后，之前的按钮全部作废，请点最新的棋盘。
- 点了棋子没变化：这是正常的，已经选中了，接着点落点就行。
- 没轮到自己：棋盘只有当前行动方能点。

</details>

<details>
<summary><b>会占用 QQ 素材库额度吗？</b></summary>

<br>

几乎不会。棋盘图随消息上传，发送后立即删除，同一时间只占用正在发送的那几张。插件启动时还会清理自己的残留图片，不碰其他插件的素材。

</details>

<details>
<summary><b>其他平台能用吗？</b></summary>

<br>

目前只支持 `qq_official` 和 `qq_official_webhook`，并且只能在群里玩。可以和 [QQ官bot自定义菜单](https://github.com/yun474/astrbot_plugin_qqofficial_buttons) 同时安装，按钮互不影响。

</details>

## 💛 字体致谢

棋盘使用了 [Noto Serif SC](https://github.com/notofonts/noto-cjk)（SIL OFL 1.1）和 [DejaVu Sans](https://dejavu-fonts.github.io/) 的子集字体，许可证见 [`core/render/fonts/`](core/render/fonts/)。

---

<div align="center">

下得开心的话，给云云点一颗 ⭐ 吧！

[更新日志](CHANGELOG.md) · [反馈问题](https://github.com/yun474/astrbot_plugin_board_games/issues) · [MIT License](LICENSE)

**交流催更 QQ 群：947667614**

> 有插件问题 / bug / 建议请优先提交 issue，加群请注明来意。

</div>
