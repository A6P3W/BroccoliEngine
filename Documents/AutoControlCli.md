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

## コマンドの一覧

詳細は以下を使用。

```powershell
broccoli.bat run --help
broccoli.bat control --help
broccoli.bat control <command> --help
```
