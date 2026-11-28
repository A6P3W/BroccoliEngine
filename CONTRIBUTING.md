# Contributing Guide

このリポジトリへのコントリビューション手順およびドキュメント管理規約を記載します。

## 開発フロー

1. バグ・要望・新機能の Intent（目的・ゴール）を GitHub Issue に起票
2. `main` ブランチから作業ブランチを作成
3. 設計判断や複数案の比較を伴う変更は、実装前に `plan.md` を作成（詳細は後述の「仕様策定とドキュメント管理」）
4. 実装・修正
5. テストを実施
6. コミット（1つの目的を持ち、そのコミット単体で説明・レビュー・取り消しができる変更の単位）
7. Pull Request を作成（関連 Issue がある場合は `Closes #<番号>` を記載）
8. レビュー・承認後にマージ

## 仕様策定とドキュメント管理

### 1. 文書の区分と正本

文書の置き場所だけで「現行仕様」「進行中の計画」「完了した計画」を区別できるようにし、各領域の正本を1つに保ちます。ディレクトリ名および文書ファイル名はリポジトリ全体の命名規則に従い、大文字スタート（PascalCase）を使用します。

- **現行仕様（`Documents/*.md`）**:
  - 開発ツール・ビルド環境セットアップ: `Documents/ToolSetup.md`、`Documents/BuildSetup.md`
  - ビルド・パッケージングツール・構成定義: `Documents/BuildAndPackagingTools.md`
  - Control 機能: `Documents/AutoControlCpp.md`、`Documents/AutoControlCli.md`
  - リフレクション: `Documents/Reflection.md`
  - アクター・コンポーネント登録システム: `Documents/ActorComponentRegistration.md`
  - ネットワーク同期・RPC・トランスポート: `Documents/NetworkReplicationAndTransport.md`
  - リソースパス仕様: `Documents/ResourcePath.md`
  - レンダリング・デバッグオーバーレイ: `Documents/RenderingAndDebugOverlay.md`
  - （ツール・テンプレート近傍の補助手順: `.vscode/DEBUG.md`、`ProjectTemplates/Default/SETUP.md`）
- **課題・要望・Intent の入口**: GitHub Issues（バグ報告・思いつき・新機能の目的と完了条件）
- **進行中の計画（タスク進捗の正本）**: `Documents/Plans/<Topic>/plan.md`（設計判断を伴う変更のみ。先頭に関連 Issue をリンク）
- **完了した計画**: `Documents/Archive/<Topic>/`

### 2. 現行仕様書（`Documents/*.md`）の記述原則

- **これからの判断基準を書く**: 過去の判断経緯や当時の検証ログではなく、「今どういう仕様か」「これからどう判断・行動するか」という普遍的なルールを書く。過去の判断経緯は `plan.md` に残す。
- **正本を1つに保つ**: 同じ手順や仕様を複数文書に重複記載せず、正本へ集約して参照リンクでつなぐ。

### 3. Issue（Intent）と `plan.md` による計画運用

- **入口の一本化（GitHub Issues）**:
  - バグ報告・思いつき・新機能の要望・Intent は GitHub Issue に起票する（Intent は `.github/ISSUE_TEMPLATE/intent.md`、バグ報告は `.github/ISSUE_TEMPLATE/bug.md` を使用する）。
  - Intent として書く内容は、**何をするか、なぜするか、ゴール（完了条件）**とする。
  - 複数案あり得る実装詳細やコード構成・具体的な数値の比較は Issue に詰め込みすぎず、`plan.md` に任せる。
- **`plan.md` の対象と役割**:
  - **対象**: 新機能の追加や、設計判断・複数案の比較・仕様の穴の解消を伴う変更。
  - **不要なケース**: 原因と直し方が明確な通常のバグ修正、小さな修正、誤記修正（Issue からそのまま修正・再発防止テスト追加・PR へ進み、原因と直し方は PR 説明文に残す）。
  - **役割**: `Documents/Plans/<Topic>/plan.md` の先頭に関連 Issue（`#<番号>`）をリンクし、選択した案、棄却した案とその理由、タスク分解と進捗を書く。
- **セッションの分離**: Issue（Intent）の整理、`plan.md` の作成、実装はそれぞれ別のセッションで行える粒度で記述する（別セッションでも Issue と `plan.md` だけで次の工程を始められるように書く）。
- **実装途中の更新**: 実装中に前提のズレや方針変更が生じた場合は、その時点で Issue や `plan.md` を更新・書き直してよい。
- **完了時の扱い**:
  1. 実装・検証が完了したら、決定した仕様や判断基準を**現行仕様の正本（`Documents/*.md`）へ反映**する。
  2. 未達の作業や将来へ送る課題があれば、別 Issue に切り出す。
  3. `Documents/Plans/<Topic>/` を `Documents/Archive/<Topic>/` へ移動し、参照リンクを更新する。
  4. PR 本文に `Closes #<番号>` を記載し、マージと同時に関連 Issue をクローズする。

## ブランチ命名規則

以下の形式を使用してください。

```text
<type>/<description>
```

例:

```text
feature/add-login
```

主な `type`:

* `feature`: 機能追加
* `fix`: バグ修正
* `refactor`: リファクタリング
* `docs`: ドキュメント変更

## コミットメッセージ

Conventional Commitsをベースに、以下の形式を使用します。

```text
<type>(<scope>): <summary(日本語)>
```

例:

```text
feat(auth): ログイン機能を追加
```

主な `type`:

* `feat`: 機能追加
* `fix`: バグ修正
* `docs`: ドキュメント変更
* `refactor`: リファクタリング

## Pull Request

.github/pull_request_template.md を参照してください。

GithubActions以外で行ったテストについては、.github/pr_test_comment_template.md を参照し、テスト結果をPull Requestにコメントしてください。

## マージ

マージ方法は `Squash and merge` を基本とします。
