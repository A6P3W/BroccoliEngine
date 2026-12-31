# Control Server を起動する

Control Server は Engine に `--control` を渡した場合だけ起動する。開発中は次のコマンドを使う。

```powershell
broccoli.bat run Debug --control
```

配布済みのゲームを直接起動する場合も、Engine の引数として `--control` を渡す。

```powershell
Publish\Debug\Binaries\Launcher.exe --control
```

Engine は `127.0.0.1:39100` から順に bind を試し、最初に確保できたポートを使う。空きポートを調べてから bind する処理は行わない。bind に成功したポートだけを使用するため、同一 PC で複数の Engine を起動してもポートは重複しない。

## 接続先を登録する

Engine は起動後、実行ファイルと同じディレクトリの `control/<pid>.json` に接続先を登録する。

```json
{
  "pid": 12340,
  "port": 39100
}
```

正常終了時には、Engine は自分の登録ファイルを削除する。

`broccoli.bat control` は対象プロジェクトの実行ファイルディレクトリ（Debug / Editor / Release）だけを調べる。JSON の形式、PID、実行ファイルパス、ポート番号を検証し、条件を満たす登録だけを接続候補にする。

```powershell
broccoli.bat control state
broccoli.bat control actors
```

有効な候補が1つなら CLI はその Engine へ接続する。複数ある場合は PID を指定して実行する。

```powershell
broccoli.bat control --pid 12340 state
```

## 画面を画像で保存する

`screenshot` は、最後に描き終えた画面を PNG で保存し、保存先を JSON で返す。既定ではゲーム画面だけが写る。

```powershell
broccoli.bat control screenshot
broccoli.bat control screenshot --output Intermediate/Check.png
broccoli.bat control screenshot --include-editor
```

```json
{"path":"C:\\BroccoliEngine\\Intermediate\\Screenshots\\20261230-210705-988593-game.png","includeEditor":false,"width":1920,"height":1080,"completedEngineUpdates":35}
```

`--output` を省略すると、`Intermediate/Screenshots/` に重複しない名前で保存する。`--output` の相対パスはリポジトリのルートを基準とし、同名のファイルは上書きする。`completedEngineUpdates` は、その画面を描いた時点の更新回数を示す。

| 指定 | 写るもの | 大きさ |
| :--- | :--- | :--- |
| なし | 2D / 3D の描画、ゲーム内 UI、ゲームが描いた ImGui | 常に 1920x1080 |
| `--include-editor` | パネルを含む Editor のウィンドウ全体 | 最後に描いたときのウィンドウの大きさ |

- ゲーム画面には、性能表示、画面ログ、黒帯、Editor の UI・グリッド・選択表示は写らない。Debug のグリッドは写る。
- ImGui の `ImDrawList::AddCallback` で登録した描画コールバックの内容は写らない。撮影は最後のフレームを描き直すため、停止中に破棄されたデータをコールバックが参照するおそれがある。撮影で確認する UI は、通常の ImGui の描画命令で描く。
- Editor のゲーム画面は、ビューポートの今の視点で写る。プレイヤーの視点を確認する場合は Debug で起動する。
- `--window-hidden` で起動した場合や、ウィンドウを最小化した場合も使える。`--control` を付けた Engine は、最小化中も更新を続ける。

変更後の画面を確認する場合は、更新を進めてから撮る。停止中に Actor を変更しただけでは、画面は描き直されない。

```powershell
broccoli.bat control stop-engine-update --wait
broccoli.bat control step-engine-update 30 --wait
broccoli.bat control screenshot
```

Python からは次のように使う。

```python
from broccoli_control import ControlClient, ControlConfig

with ControlClient(ControlConfig(Port=39100)) as Client:
  Result = Client.capture_screenshot(IncludeEditor=False)
  # Result.Png, Result.Width, Result.Height, Result.CompletedEngineUpdates
```

HTTP API は `GET /api/v1/screenshot?includeEditor=true|false` で、成功時は `image/png`、失敗時は JSON を返す。

| 状態コード | 原因 | 対処 |
| :--- | :--- | :--- |
| 400 | Editor のない構成で Editor を含めた。引数が正しくない | 指定を直す |
| 409 | 起動後またはレベル切替後に 1 フレームも描いていない | 1 回以上更新を進める |
| 409 | 別の撮影が進行中 | 完了後に再試行する |
| 409 | レベルを開いたため Editor の UI が表示されていない | Editor を起動し直すか、ゲーム画面だけを撮る |
| 409 | Editor のウィンドウが 8,294,400 画素（3840x2160 相当）を超えている | ウィンドウを小さくする |
| 500 | 画像の確保・読み取り・PNG 変換に失敗した。PNG が 32 MiB を超えた | Engine のログと空きメモリを確認する |

撮影機能を変更した場合は、対象の構成をビルドしてから実機テストを実行する。

```powershell
uv run --project Tools/Control --frozen --with pillow python Tools/Control/tests/live_engine_screenshot.py Debug
uv run --project Tools/Control --frozen --with pillow python Tools/Control/tests/live_engine_screenshot.py Editor
```

## ゲームに入力を送る

`send-input` は、キーボード、マウス、ゲームパッドの入力をゲームに送る。送った入力は、人が操作したときと同じ割り当てと判定（押した瞬間・押し続け・離した瞬間）を通る。

```powershell
broccoli.bat control stop-engine-update --wait
broccoli.bat control send-input "W:30" "Space:1@10"
broccoli.bat control step-engine-update 31 --wait
```

```json
{"updatesUntilIdle":31,"continued":[]}
```

この例は、次の更新から W を 30 更新押し、10 更新後に Space を 1 更新だけ押す。書き方は `名前[=値][:更新数][@開始までの更新数]` で、更新数の既定は 1、開始の既定は 0。

- 長さの単位は秒ではなく更新数。1 つの予定は 1800 更新、1024 項目まで。期限なしで押し続けることはできない。
- 離した瞬間は、押し終わった次の更新で届く。30 更新押す場合、全部離れるまでに 31 更新かかる。応答の `updatesUntilIdle` がその数を示す。
- 新しい予定は、残りの予定を置き換える。続けて押す入力は、新しい予定にも書く。前から離さずに続く入力は、応答の `continued` に入る。続けて 2 回押す場合は、`"Space:1" "Space:1@2"` のように 1 つの予定で送る。
- 入力を 1 つも書かずに `send-input` を実行すると、押しているものを全部離し、Control の操作を続ける。
- 同じコマンドは、更新を止めずに動かしているゲームにも使える。
- ウィンドウの非表示、最小化、非フォーカスでも届く。

### 使える入力

| 入力 | 名前 | 値 |
| :--- | :--- | :--- |
| キー | `A`〜`Z`、`Zero`〜`Nine`、`Up`、`Down`、`Left`、`Right`、`Space`、`Enter`、`Escape`、`Backspace`、`Delete`、`LeftShift`、`RightShift`、`LeftControl`、`RightControl` | なし |
| マウスのボタン | `MouseLeft`、`MouseRight`、`MouseMiddle` | なし |
| マウスの位置 | `MousePosition` | `x,y`。`screenshot` のゲーム画面と同じ座標（0〜1919、0〜1079） |
| ホイール | `MouseWheel` | 数値。1 段が 1 |
| パッドのボタン | `GamepadSouth`、`GamepadEast`、`GamepadWest`、`GamepadNorth`、`GamepadStart`、`GamepadBack`、`GamepadDPadUp`、`GamepadDPadDown`、`GamepadDPadLeft`、`GamepadDPadRight`、`GamepadLeftBumper`、`GamepadRightBumper`、`GamepadLeftStick`、`GamepadRightStick` | なし |
| パッドのスティック | `GamepadLeftX`、`GamepadLeftY`、`GamepadRightX`、`GamepadRightY` | -1〜1。実機と同じく、0.2 未満の傾きは 0 になる |
| パッドのトリガー | `GamepadLeftTrigger`、`GamepadRightTrigger` | 0〜1 |

`MousePosition` と `MouseWheel` は 1 更新だけの指定なので、更新数を付けられない。位置は次に指定するまで残る。ドラッグは、位置を複数並べる。

ホイールの値が届くのは指定した 1 更新だけで、`updatesUntilIdle` はそれを届けるまでの数を示す。値が 0 に戻るのは、その次の更新になる。

```powershell
broccoli.bat control send-input "MouseLeft:3" "MousePosition=740,320" "MousePosition=770,350@1" "MousePosition=800,380@2"
broccoli.bat control send-input "GamepadLeftX=0.8:30" "GamepadSouth:1@5"
```

レベルを開いた直後や、ゲームが操作する Actor を替えた直後の 1 更新では、割り当てた操作が呼ばれない。先に 1 更新進めるか、開始を `@1` 以降にする。

### 人の入力との切り替え

`send-input` を受け付けると、人のキーボード、マウス、ゲームパッドはゲームに届かなくなる。次のどちらかで人に戻る。

- `release-input` を実行する。
- 更新を止めずに動かしている間に、予定が終わってから 1800 更新（60 FPS で 30 秒）たつ。停止中とステップ実行の更新は数えない。

```powershell
broccoli.bat control release-input
```

- 切り替えるときに何か押されていれば、先に 1 更新かけて全部離す。その分だけ `updatesUntilIdle` が増える。
- Control の操作は、マウス位置が画面中央 (960, 540) の状態から始まる。
- レベルを切り替えると、残りの予定を捨てて全部離す。Control の操作は続く。
- ゲームが ImGui で描くボタンと Editor のパネルには `send-input` は届かず、いつでも人が操作できる。

今の状態は `state` の `input` で確かめる。

```json
{"owner":"control","startedUpdate":1201,"remainingUpdates":21,"pressed":["W"]}
```

| 項目 | 内容 |
| :--- | :--- |
| `owner` | `human`（人）、`control`（Control）、`releasing`（次の更新で離して人に戻る） |
| `startedUpdate` | 最後に送った予定を使い始めた更新の番号。まだ使っていなければ `null` |
| `remainingUpdates` | 全部離れるまでの残りの更新数 |
| `pressed` | Control が押している入力 |

応答を受け取れなかった場合は、送り直す前に `state` で受け付け済みかを確かめる。クライアントは自動で再送しない。レベルの切り替えで予定が捨てられたかは、`state` の `sceneGeneration` が増えたかで分かる。

Python からは次のように使う。

```python
from broccoli_control import ControlClient, ControlConfig

with ControlClient(ControlConfig(Port=39100)) as Client:
  Accepted = Client.send_input(
    [
      {"input": "W", "updates": 30},
      {"input": "Space", "at": 10},
      {"input": "MousePosition", "x": 960, "y": 540},
      {"input": "GamepadLeftX", "value": 0.8, "updates": 30},
    ]
  )
  # Accepted.UpdatesUntilIdle, Accepted.Continued
  Client.release_input()
```

HTTP API では、system command の `send_input`（引数は `{"inputs": [...]}`）と `release_input` を使う。

| 状態コード | 原因 | 対処 |
| :--- | :--- | :--- |
| 400 | 知らない名前、範囲外の値、同じ入力の重なり、同じボタンを離す間がない。1 項目でも不正なら全体を受け付けない | エラーの理由と、名前の一覧に従って直す |
| 409 | ステップ実行中 | 完了を待つか、`stop-engine-update` で打ち切ってから送る |
| 409 | Editor の編集画面を表示している | `open_level_by_path` などでゲームのレベルを開く |

Editor でゲームのレベルを開いた場合、ウィンドウにはゲーム画面が出ない。様子は `screenshot` で確かめる。

入力機能を変更した場合は、Debug をビルドしてから単体テストを、対象の構成をビルドしてから実機テストを実行する。

```powershell
pwsh -NoProfile -File Tests/ControlInput/Run-ControlInputTests.ps1
uv run --project Tools/Control --frozen --with pillow python Tools/Control/tests/live_engine_input.py Debug
uv run --project Tools/Control --frozen --with pillow python Tools/Control/tests/live_engine_input.py Editor
```

## コマンドの一覧

詳細は以下を使用。

```powershell
broccoli.bat run --help
broccoli.bat control --help
broccoli.bat control <command> --help
```
