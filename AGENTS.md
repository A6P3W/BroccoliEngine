変数名は大文字スタート
m_は不要
charset = utf-8
end_of_line = lf

変更したファイルには.clang-formatを適用し、ファイル保存形式も従う。

BroccoliEngineソリューションの変更後のビルドテスト方法
BroccoliEngineフォルダの./broccoli.bat build {必要な構成}

必要な構成はDebug必須、Editorが必要とされる場合はEditorも指定すること。

c++26環境

開発開始前に確認：CONTRIBUTING.md

作業時のブランチ・コミット・PR運用および仕様策定・ドキュメント管理（Issue / `plan.md` の運用と正本への反映）は `CONTRIBUTING.md` に従う。

control機能使用方法
[Auto-Control-CLI](Documents/AutoControlCli.md)

broccoli.batを使用してビルド、実行。
詳細はbroccoli.bat --helpを参照。

## 必要なときだけ参照（各領域の正本）

- ブランチ・コミット・PR運用・仕様策定（Issue / `plan.md`）と文書管理規約: `CONTRIBUTING.md`
- 開発ツール・ビルド環境セットアップ: `Documents/ToolSetup.md`、`Documents/BuildSetup.md`
- ビルド・パッケージングツール・構成定義: `Documents/BuildAndPackagingTools.md`
- VS Code デバッグ手順: `.vscode/DEBUG.md`
- Control 機能（C++ / CLI）: `Documents/AutoControlCpp.md`、`Documents/AutoControlCli.md`
- リフレクション: `Documents/Reflection.md`
- アクター・コンポーネント登録システム: `Documents/ActorComponentRegistration.md`
- ネットワーク同期・RPC・トランスポート: `Documents/NetworkReplicationAndTransport.md`
- リソースパス仕様: `Documents/ResourcePath.md`
- レンダリング・デバッグオーバーレイ: `Documents/RenderingAndDebugOverlay.md`
- 進行中の計画: GitHub Issues と `Documents/Plans/<Topic>/plan.md`（完了後は `Documents/Archive/<Topic>/`）

毎回の全文書読み込みは求めない。変更に必要な箇所だけを読む。
