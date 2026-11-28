# ドキュメント管理方針の導入と文書集約の計画

作成日: 2026-11-28 ／ 状態: **フェーズ 1〜2 完了（アーカイブ済み）** ／ 関連 Issue: #193

---

## 1. 検討した案・選ばれた案・棄却された案の理由

### 論点 1：ルート直下のドキュメントディレクトリおよびファイル命名規則

| 案 | 内容 | 採否 | 理由 |
| :--- | :--- | :--- | :--- |
| **案 1（採用）** | **既存のフォルダ大文字規則（PascalCase）に合わせ、ルート直下を `Documents/`、計画類を `Documents/Plans/<Topic>/plan.md`・`Documents/Archive/<Topic>/` とし、集約する仕様書も ASCII PascalCase に統一する** | **採用** | リポジトリのルート配下（`Bin`, `Engine`, `Launcher`, `ProjectTemplates`, `Tests`, `Tools` 等）および既存の `ToolSetup.md`・`BuildSetup.md`・`Reflection.md` と命名規則を一貫させられ、スペース・日本語ファイル名によるリンクや CLI の扱いにくさも解消できるため。 |
| 案 2（棄却） | 小文字の `docs/plans/`・`docs/archive/` や既存の日本語・スペース入りファイル名をそのまま維持する | 棄却 | 既存のフォルダ大文字規則と不整合になり、リンク記述やコマンドラインからの参照も煩雑になるため。 |

### 論点 2：導入の段階分け（計画構成と既存ドキュメント集約の順序）

| 案 | 内容 | 採否 | 理由 |
| :--- | :--- | :--- | :--- |
| **案 1（採用）** | **2 段階で進める。フェーズ 1 で管理方針・Issue/PR テンプレート・`Documents/Plans/`・`Documents/Archive/` を導入して本計画を配置し、フェーズ 2 で既存の現行仕様書をルート直下の `Documents/` へ集約・リネームして参照リンクを更新する** | **採用** | 運用方針の導入と既存ファイルの移動・リンク更新を順序立てて進め、漏れなく検証できるため。 |
| 案 2（棄却） | 既存ドキュメントを `Engine/Documents/` 等に分散させたまま残す | 棄却 | 現行仕様の正本が複数ディレクトリに散らばった状態が続き、置き場所で役割を見分ける目的を満たせないため。 |

### 論点 3：Intent と運用規約の管理方法

| 案 | 内容 | 採否 | 理由 |
| :--- | :--- | :--- | :--- |
| **案 1（採用）** | **Intent とバグ報告の入口は GitHub Issues に一本化し、設計判断を伴う変更のみ `Documents/Plans/<Topic>/plan.md` を作成する。運用規約は `CONTRIBUTING.md` に集約し、`AGENTS.md` からは参照のみ行う** | **採用** | `AGENTS.md` のコンテキスト肥大化を防ぎつつ、Issue と `plan.md` の役割分担を明確にできるため。 |
| 案 2（棄却） | `intent.md` をリポジトリ内の Markdown ファイルとして管理する | 棄却 | GitHub Issues との二重管理になりやすく、課題の入口が分散するため。 |

---

## 2. 既存ドキュメントの集約・リネーム対応表

| 移動前 | 移動後 | 備考 |
| :--- | :--- | :--- |
| `Engine/Documents/ToolSetup.md` | `Documents/ToolSetup.md` | 移動 |
| `Engine/Documents/BuildSetup.md` | `Documents/BuildSetup.md` | 移動 |
| `Tools/Build/Build and Packaging Tools.md` | `Documents/BuildAndPackagingTools.md` | 移動・リネーム（`Engine/Build.md`・`Engine/EngineCore/Include.md` の内容を統合） |
| `Engine/Documents/Auto-Control-C++使用方法.md` | `Documents/AutoControlCpp.md` | 移動・リネーム |
| `Engine/Documents/Auto-Control-CLI使用方法.md` | `Documents/AutoControlCli.md` | 移動・リネーム |
| `Engine/Documents/Reflection.md` | `Documents/Reflection.md` | 移動 |
| `Engine/Documents/アクター・コンポーネント登録システム 開発ガイド.md` | `Documents/ActorComponentRegistration.md` | 移動・リネーム |
| `Engine/Documents/ネットワーク同期・RPC・トランスポート 開発ガイド.md` | `Documents/NetworkReplicationAndTransport.md` | 移動・リネーム |
| `Engine/Documents/リソースパス仕様書-開発ガイド.md` | `Documents/ResourcePath.md` | 移動・リネーム |
| `Engine/Documents/レンダリング・デバッグオーバーレイ 開発ガイド.md` | `Documents/RenderingAndDebugOverlay.md` | 移動・リネーム |
| `Engine/Build.md` | （削除） | `Documents/BuildAndPackagingTools.md` へ統合 |
| `Engine/EngineCore/Include.md` | （削除） | `Documents/BuildAndPackagingTools.md` へ統合 |

※ `.vscode/DEBUG.md`、`ProjectTemplates/Default/SETUP.md`、`ProjectTemplates/Default/.vscode/DEBUG.md.template`、`Tests/` 配下のテスト手順は対象ツール・テンプレート・テスト近傍の配置を維持し、参照リンクのみ更新した。

---

## 3. タスク分解

### フェーズ 1：ドキュメント管理方針と計画構成の導入

- [x] **T1. Issue / PR テンプレートの整備**
  - `.github/ISSUE_TEMPLATE/intent.md`、`.github/ISSUE_TEMPLATE/bug.md` を追加する。
  - `.github/pull_request_template.md` に `## 関連 Issue`（`Closes #{番号}`）を追加する。
- [x] **T2. 運用規約と正本マップの整備**
  - `CONTRIBUTING.md` の開発フローを更新し、「仕様策定とドキュメント管理」セクションを追加する。
  - `AGENTS.md` に `CONTRIBUTING.md` への導線と「必要なときだけ参照（各領域の正本）」一覧を追加する。
- [x] **T3. 計画ディレクトリの作成と最初の計画の配置**
  - `Documents/Plans/`・`Documents/Archive/` を作成し、本計画を配置する。

### フェーズ 2：既存ドキュメントのルート直下 `Documents/` への集約・リネーム

- [x] **T4. 既存ドキュメントの移動先・ファイル名規約・重複整理方針の確定**
  - 既存ドキュメントを `Documents/` 配下へ集約・ASCII PascalCase リネームし、`Engine/Build.md` と `Engine/EngineCore/Include.md` を `Documents/BuildAndPackagingTools.md` へ統合する方針を確定する。
- [x] **T5. 既存ドキュメントの移動・リネームと統合**
  - 対応表に沿ってファイルを移動・リネーム・統合する。
- [x] **T6. 参照リンクの更新と本計画のアーカイブ**
  - `README.md`、`AGENTS.md`、`CONTRIBUTING.md`、`.vscode/DEBUG.md`、`ProjectTemplates/Default/` の参照リンクをすべて更新し、リンク切れがないことを確認する。
  - 本計画を `Documents/Archive/DocsManagement/plan.md` へ移動する。
