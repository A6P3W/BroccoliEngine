#pragma once

#include <cstdint>
#include <nlohmann/json.hpp>
#include <optional>
#include <span>
#include <string>
#include <vector>

#include "BroccoliEngineAPI.h"
#include "InputState.h"

/// @brief 予定の1項目。使える項目と範囲は入力の種類で決まり、FControlInput::Sendが検証する。
struct FInputItem {
  std::string Input;
  int64_t At = 0;                  ///< 次の更新から何更新後に始めるか
  std::optional<int64_t> Updates;  ///< 押し続ける更新数（省略時は1）
  std::optional<double> Value;     ///< ホイールの量、ゲームパッドの軸の値
  std::optional<int64_t> X;
  std::optional<int64_t> Y;
};

struct FInputUpdateContext {
  uint64_t UpdateNumber = 0;         ///< これから完了する更新の通算番号
  bool IsStep = false;               ///< ステップ実行の更新か
  bool CanReadPhysicalInput = true;  ///< 人の入力を読んでよいか（ウィンドウのリサイズ中はfalse）
};

/// @brief Controlが送った入力の予定、現在の状態、入力の持ち主（人かControlか）を管理するクラス。
class BROCCOLI_ENGINE_API FControlInput {
 public:
  static constexpr int64_t MaxScheduleUpdates = 1800;
  static constexpr std::size_t MaxItems = 1024;
  /// @brief 予定の終了後、この回数だけ自動更新が進むと人へ戻す。
  static constexpr uint32_t IdleUpdatesBeforeRelease = 1800;

  /// @brief 予定を検証し、残りの予定を置き換える。人が操作していた場合はControlの操作を始める。
  /// @param PhysicalInputHeld 人の入力で押されたままのものがあるか
  /// @return 受付結果またはエラーのJSON。1項目でも不正なら何も変えない
  nlohmann::json Send(std::span<const FInputItem> Items, bool PhysicalInputHeld);

  /// @brief 予定を捨てて人へ戻す。押しているものがあれば、次の更新で離してから戻す。
  void Release();

  /// @brief 予定だけを捨てる。押しているものは次の更新で離し、Controlの操作は続ける。
  void Clear();

  /// @brief 予定を1更新分だけ進める。
  /// @return 3つのデバイスへ渡す状態。Controlが操作していなければnullptr
  const FInputState* Advance(const FInputUpdateContext& Context);

  nlohmann::json GetState() const;

 private:
  enum class EOwner { Human, Control, Releasing };

  void ApplySchedule(int64_t Update);
  void ReleaseAll();

  EOwner Owner = EOwner::Human;
  FInputState State;
  std::vector<FInputItem> Schedule;
  int64_t ScheduleLength = 0;  ///< 全部離れるまでの更新数
  int64_t NextUpdate = 0;      ///< 次に使う予定の位置
  uint32_t IdleUpdates = 0;
  bool DevicesFollowState = false;  ///< デバイスが最後に受け取ったのがStateか（人の入力ならfalse）
  bool ReleaseBeforeSchedule = false;  ///< 予定の前に、前の持ち主の入力を1更新かけて離すか
  bool RecordStart = false;
  std::optional<uint64_t> StartedUpdate;
};
