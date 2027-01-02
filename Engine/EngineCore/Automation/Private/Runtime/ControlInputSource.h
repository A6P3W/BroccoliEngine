#pragma once

#include <cstdint>
#include <nlohmann/json.hpp>
#include <optional>
#include <span>
#include <string>
#include <vector>

#include "InputSource.h"

class FEngineUpdateControl;

/// @brief 予定の1項目。使える項目と範囲は入力の種類で決まり、ControlInputSource::Sendが検証する。
struct FInputItem {
  std::string Input;
  int64_t At = 0;                  ///< 次の更新から何更新後に始めるか
  std::optional<int64_t> Updates;  ///< 押し続ける更新数（省略時は1）
  std::optional<double> Value;     ///< ホイールの量、ゲームパッドの軸の値
  std::optional<int64_t> X;
  std::optional<int64_t> Y;
};

/// @brief Controlが送った入力の予定を持ち、1更新ずつ答える入力元。
/// @details だれの番かはInputManagerに尋ねる。番を持ったまま消してはいけない（先にReleaseを呼ぶ）。
class ControlInputSource final : public IInputSource {
 public:
  static constexpr int64_t MaxScheduleUpdates = 1800;
  static constexpr std::size_t MaxItems = 1024;
  /// @brief 予定の終了後、この回数だけ自動更新が進むと人へ戻す。
  static constexpr uint32_t IdleUpdatesBeforeRelease = 1800;

  explicit ControlInputSource(const FEngineUpdateControl& InUpdateControl);

  /// @brief 予定を検証し、残りの予定を置き換える。人の番だった場合はControlの番にする。
  /// @return 受付結果またはエラーのJSON。1項目でも不正なら何も変えない
  nlohmann::json Send(std::span<const FInputItem> Items);

  /// @brief 予定を捨てて人に番を返す。押しているものは、次の更新でInputManagerが離す。
  void Release();

  /// @brief 前回の呼び出しからレベルが切り替わっていれば、予定だけを捨てる。
  /// 押しているものは次の更新で離し、Controlの番は続ける。コマンドを処理する直前に呼ぶ。
  void DiscardScheduleOnLevelChange();

  nlohmann::json GetState() const;

  void Restart() override;
  FInputRead Read() override;

 private:
  void ClearSchedule();

  const FEngineUpdateControl& UpdateControl;
  uint64_t SceneGeneration = 0;  ///< 最後に確認したレベル切り替えの回数
  std::vector<FInputItem> Schedule;
  int64_t ScheduleLength = 0;  ///< 全部離れるまでの更新数
  int64_t NextUpdate = 0;      ///< 次に使う予定の位置
  uint32_t IdleUpdates = 0;
  bool RecordStart = false;
  std::optional<uint64_t> StartedUpdate;
  int MouseX = 0;
  int MouseY = 0;
};
