#pragma once

#include <cstdint>
#include <memory>
#include <optional>

#include "BroccoliEngineAPI.h"
#include "EngineUpdateControl.h"
#include "FrameCapture.h"

class FAutomationSubsystem;

class BROCCOLI_ENGINE_API Application {
 public:
  Application();
  ~Application();

  bool Run();

  static void SetWindowResolution(int Width, int Height);
  static void SetGameSetupCallback(void (*Callback)());
  static void QuitGame();
  /// @brief アプリケーションが保持するエンジン更新制御クラスを取得する。
  static FEngineUpdateControl* GetUpdateControl();
  static void* GetImGuiContext();
  /// @brief Editorの編集画面を表示中かを返す。Editorでもゲームのレベルを開いた後はfalse。
  static bool IsEditorScreenActive();
  /// @brief 最後に描き終えたフレームの画素を読み取る。メインスレッドのフレームの外で呼ぶ。
  /// @param IncludeEditor trueならEditorのUIを含むウィンドウ全体、falseなら1920x1080のゲーム画面
  static FFrameCaptureResult CaptureFrame(bool IncludeEditor);

 private:
  /// @brief 1フレーム分の各サブシステムおよびWorldの更新処理を行う。
  /// @param DeltaTime
  /// @param ProcessInput 人の入力を読むかどうか（ウィンドウリサイズ中はfalse）
  /// @return 更新が正常に行われた場合はtrue
  bool EngineUpdate(float DeltaTime, bool ProcessInput);
  /// @brief Control機能のコマンドキューを処理する。
  void ControlUpdate();
  /// @brief 描き終えたフレームに対する撮影要求を処理する。
  void CaptureUpdate();
  /// @brief 保留中のシーン切替を実行し、Editor用オフスクリーンバッファを更新する。
  /// @return レベル切替完了後の指定により、直後にエンジン更新を停止する場合はtrue
  bool ProcessSceneChanges();
  /// @brief 通常ループおよびウィンドウリサイズ時の1フレーム進行を統括。
  /// @param DeltaTime
  /// @param ProcessInput 人の入力を読むかどうか
  /// @param CompleteFrame フレーム終了時にOSイベント処理・FPS待機まで行うかどうか
  void Tick(float DeltaTime, bool ProcessInput, bool CompleteFrame);
  bool Draw(bool CompleteFrame);
  void Shutdown();
  void InitializeAutomation();
  bool InitOffscreenBuffer(int Width, int Height);
  void DrawEditorGameView();
  FFrameCaptureResult CaptureLastFrame(bool IncludeEditor) const;
  FFrameCaptureResult CaptureGameView() const;
  FFrameCaptureResult CaptureEditorWindow() const;

  /// @brief エンジン更新の停止・再開・ステップ実行および非同期操作の状態管理。
  FEngineUpdateControl UpdateControl;
  /// @brief OSのモーダルリサイズループ等によるTickの再入を防ぐガードフラグ。
  bool TickInProgress = false;
  float DeltaTime = 0.0f;
  bool RaylibInitialized = false;
  bool AudioInitialized = false;
  bool ImGuiInitialized = false;
  void* OffscreenBuffer = nullptr;
  /// @brief Editor専用の描画を除いたゲーム画面。EditorでControlが有効な場合だけ確保する。
  void* EditorGameViewBuffer = nullptr;
  /// @brief 最後に描き終えたフレームのシーン世代。1フレームも描いていなければ空。
  std::optional<uint64_t> DrawnSceneGeneration;

  std::unique_ptr<FAutomationSubsystem> AutomationSubsystem;
};
