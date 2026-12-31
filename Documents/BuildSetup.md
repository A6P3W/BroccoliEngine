# ビルド環境セットアップ手順 (BuildSetup)

BroccoliEngine をビルドできるようにするためのプロジェクト初期セットアップ手順です。

※ 開発ツール自体のインストールがまだお済みでない場合は、先に [ToolSetup.md](./ToolSetup.md) を参照してインストールを完了してください。

---

## 1. Python ツール環境の同期 (uv)

BroccoliEngine では、ビルド成果物のランタイム配置、パッケージング、レベル変換などの処理を内製 Python ツールで行います。そのため、ツールの依存関係を事前に同期しておく必要があります。

リポジトリルートから以下を実行します：

```cmd
cd Tools\Build
uv sync
cd ..\..
```

> **Note (ゲームプロジェクトの場合):**  
> 展開済みゲームプロジェクトの場合は、`cd BroccoliEngine\Tools\Build` で実行してください。

---

## 2. CMake User Preset の設定 (CMakeUserPresets.json)

ローカル環境固有の vcpkg パスおよび MinGW-w64 GCC のパスを設定します。

リポジトリルートでテンプレートファイルをコピーして `CMakeUserPresets.json` を作成します：

```cmd
copy CMakeUserPresets.json.template CMakeUserPresets.json
```

作成された `CMakeUserPresets.json` をテキストエディタで開き、以下のプレースホルダーをご自身の環境に合わせて置き換えます：

```json
{
  "version": 6,
  "configurePresets": [
    {
      "name": "windows-x64-local",
      "displayName": "Windows x64 Local",
      "description": "Ninja Multi-Config / MinGW-w64 GCC / local vcpkg override",
      "inherits": "windows-x64",
      "environment": {
        "VCPKG_ROOT": "{YOUR_VCPKG_ROOT_DIRECTORY}",
        "PATH": "{YOUR_MINGW_BIN_DIRECTORY};$penv{SystemRoot}/System32;$penv{SystemRoot}/System32/WindowsPowerShell/v1.0;$penv{ProgramFiles}/PowerShell/7;$penv{LOCALAPPDATA}/Microsoft/WindowsApps/Microsoft.PowerShell_8wekyb3d8bbwe;$penv{ProgramFiles}/Git/cmd"
      },
      "cacheVariables": {
        "CMAKE_C_COMPILER": "{YOUR_MINGW_BIN_DIRECTORY}/gcc.exe",
        "CMAKE_CXX_COMPILER": "{YOUR_MINGW_BIN_DIRECTORY}/g++.exe"
      }
    }
  ],
  ...
}
```

### 入力項目の説明

* **`{YOUR_VCPKG_ROOT_DIRECTORY}`**:  
  vcpkg のルートディレクトリパスを指定します。（例: `C:/vcpkg`）
* **`{YOUR_MINGW_BIN_DIRECTORY}`**:  
  MinGW-w64 GCC および Ninja が配置されている `bin` ディレクトリパスを指定します。（例: `C:/msys64/mingw64/bin`）

> **Note:** `CMakeUserPresets.json` は個人環境設定のため、Git 管理対象外となっています。

### ビルド時の PATH

`windows-x64-local` の `PATH` は、呼び出し元の `PATH` を引き継がない固定の内容です。vcpkg の triplet `x64-mingw-static` は `PATH` をバイナリキャッシュのキー (ABI) に含めるため、`PATH` がワークツリーやシェルごとに変わると、保存済みライブラリを使わずに作り直してしまいます。`$penv{PATH}` は追加しないでください。

| 場所 | 使う道具 |
| --- | --- |
| `{YOUR_MINGW_BIN_DIRECTORY}` | GCC、binutils、Ninja |
| `System32` | `cmd` などの Windows 標準コマンド |
| `System32/WindowsPowerShell/v1.0` | Windows PowerShell（PowerShell 7 がない場合） |
| `PowerShell/7`、`WindowsApps/Microsoft.PowerShell_8wekyb3d8bbwe` | PowerShell 7（MSI 版、Microsoft Store / MSIX 版） |
| `Git/cmd` | Git |

* 上記以外の場所に入れた道具がビルドで必要な場合は、その場所だけを `PATH` に追記します。
* `uv` は `PATH` に追記する必要はありません。`broccoli.bat` 経由では `uv run` が渡す環境変数 `UV` を使います。`cmake` を直接実行する場合は `%USERPROFILE%\.local\bin` と WinGet の配置先を探します。別の場所にある場合は `-DBROCCOLI_UV_EXECUTABLE=<uv.exe のパス>` を指定してください。
* 保存済みライブラリは、`PATH` の内容が同じビルドの間で使い回されます。`PATH` はユーザーごとのフォルダを含むため、ユーザー間では共有されません。

### 既存の `CMakeUserPresets.json` の更新

`PATH` に `$penv{PATH}` が残っている場合は、次の手順で更新します。`CMakeUserPresets.json` は Git 管理対象外なので、自動では更新されません。

1. `CMakeUserPresets.json` の `environment.PATH` を、`CMakeUserPresets.json.template` の `PATH` に置き換え、`{YOUR_MINGW_BIN_DIRECTORY}` を自分の値にします。独自の設定がなければ、テンプレートをコピーし直してプレースホルダーを置き換えても構いません。
2. ワークツリーごとに `CMakeUserPresets.json` がある場合は、それぞれ更新します。
3. 構成済みのワークツリーでは `broccoli.bat build Debug --reconfigure` を実行します。`PATH` が変わるため、更新後の最初の1回は vcpkg のライブラリを作り直します。

---

## 3. 初期 Configure の確認（任意）

設定が正しいか確認したい場合は、リポジトリルートで CMake の configure を直接実行して確認できます：

```cmd
cmake --preset windows-x64-local
```

エラーが表示されず正常に完了すれば、ビルド環境の準備は完了です。

---
