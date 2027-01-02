#include <cassert>
#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "BroccoliRaylib.h"
#include "ControlInputSource.h"
#include "EngineUpdateControl.h"
#include "GamePadDevice.h"
#include "InputManager.h"
#include "KeyboardDevice.h"
#include "MouseDevice.h"

// 装置が読むraylibの関数だけを差し替え、人の入力をこのプロセスの中で作る。
namespace {
struct FPhysicalInput {
  std::set<int> Keys;
  std::set<int> MouseButtons;
  std::set<int> GamepadButtons;
  float Wheel = 0.0f;
  Vector2 MousePosition{};
  int ScreenWidth = 1920;
  int ScreenHeight = 1080;
  bool GamepadConnected = true;
  float LeftX = 0.0f;
  std::map<int, float> OtherAxes;  ///< 省略時は、スティックが0、トリガーが-1（離した状態）
};
FPhysicalInput Physical;
}  // namespace

extern "C" {
bool IsKeyDown(int Key) { return Physical.Keys.contains(Key); }
bool IsMouseButtonDown(int Button) { return Physical.MouseButtons.contains(Button); }
float GetMouseWheelMove(void) { return Physical.Wheel; }
Vector2 GetMousePosition(void) { return Physical.MousePosition; }
int GetScreenWidth(void) { return Physical.ScreenWidth; }
int GetScreenHeight(void) { return Physical.ScreenHeight; }
bool IsGamepadAvailable(int Gamepad) { return Gamepad == 0 && Physical.GamepadConnected; }
bool IsGamepadButtonDown(int, int Button) { return Physical.GamepadButtons.contains(Button); }
float GetGamepadAxisMovement(int, int Axis) {
  if (Axis == GAMEPAD_AXIS_LEFT_X) return Physical.LeftX;
  if (Physical.OtherAxes.contains(Axis)) return Physical.OtherAxes[Axis];
  return Axis == GAMEPAD_AXIS_LEFT_TRIGGER || Axis == GAMEPAD_AXIS_RIGHT_TRIGGER ? -1.0f : 0.0f;
}
}

namespace {
FEngineUpdateControl UpdateControl;
uint64_t LastUpdate = 0;
uint64_t LevelRequest = 0;

KeyboardDevice& Keyboard() { return *InputManager::GetInstance().GetDevice<KeyboardDevice>(); }
MouseDevice& Mouse() { return *InputManager::GetInstance().GetDevice<MouseDevice>(); }
GamepadDevice& Gamepad() { return *InputManager::GetInstance().GetDevice<GamepadDevice>(); }
ControlInputSource& Control() {
  static ControlInputSource Source(UpdateControl);
  return Source;
}

void Advance(bool IsStep = true, bool CanReadPhysicalInput = true) {
  if (IsStep) {
    if (UpdateControl.IsRunning()) UpdateControl.Stop();
    UpdateControl.Step(1);
  } else if (!UpdateControl.IsRunning()) {
    UpdateControl.Start();
  }
  assert(UpdateControl.BeginUpdate());
  assert(UpdateControl.IsStepUpdate() == IsStep);
  InputManager::GetInstance().Update(CanReadPhysicalInput);
  UpdateControl.CompleteUpdate();
  LastUpdate = UpdateControl.GetCompletedUpdates();
}

/// @brief レベルの切り替えに成功し、Automationが次のコマンドを処理する直前までを再現する。
void ChangeLevel() {
  UpdateControl.OnSceneProcessed(++LevelRequest, true);
  Control().DiscardScheduleOnLevelChange();
}

nlohmann::json Send(const std::vector<FInputItem>& Items) { return Control().Send(Items); }

FInputItem Press(std::string Input, int64_t Updates = 1, int64_t At = 0) {
  return {.Input = std::move(Input), .At = At, .Updates = Updates};
}
FInputItem Position(int64_t X, int64_t Y, int64_t At = 0) {
  return {.Input = "MousePosition", .At = At, .X = X, .Y = Y};
}
FInputItem Amount(std::string Input, double Value, int64_t At = 0) {
  return {.Input = std::move(Input), .At = At, .Value = Value};
}

/// @return S: 押した瞬間、P: 押し続け、R: 離した瞬間、-: なし
template <class TDevice, class TCode>
char Phase(const TDevice& Device, TCode Code) {
  const bool Start = Device.GetPressStart(Code);
  const bool Release = Device.GetRelease(Code);
  assert(!(Start && Release));
  if (Start) return 'S';
  if (Release) return 'R';
  return Device.GetPressing(Code) ? 'P' : '-';
}

std::string Record(EKey Key, int Updates, bool IsStep = true, bool CanReadPhysicalInput = true) {
  std::string Phases;
  for (int Index = 0; Index < Updates; ++Index) {
    Advance(IsStep, CanReadPhysicalInput);
    Phases += Phase(Keyboard(), Key);
  }
  return Phases;
}

void Reset() {
  Physical = {};
  Control().Release();
  Advance();
  Advance();
  Advance();
  assert(Control().GetState().at("owner") == "human");
  assert(!InputManager::GetInstance().IsHoldingInput());
}

void ExpectInvalid(const std::vector<FInputItem>& Items, const std::string& Text) {
  const nlohmann::json Before = Control().GetState();
  const nlohmann::json Result = Send(Items);
  assert(Result.at("error").at("code") == "INVALID_ARGUMENT");
  assert(Result.at("error").at("message").get<std::string>().contains(Text));
  assert(Control().GetState() == Before);
}

void TestScheduleProducesEachEdgeOnce() {
  Reset();
  const uint64_t Base = LastUpdate;
  const auto Accepted = Send({Press("W", 30), Press("Space", 1, 10)});
  assert(Accepted.at("updatesUntilIdle") == 31);
  assert(Accepted.at("continued").empty());
  assert(Control().GetState().at("startedUpdate").is_null());

  std::string W;
  std::string Space;
  for (int Index = 0; Index < 32; ++Index) {
    Advance();
    W += Phase(Keyboard(), EKey::W);
    Space += Phase(Keyboard(), EKey::Space);
  }
  assert(W == "S" + std::string(29, 'P') + "R-");
  assert(Space == std::string(10, '-') + "SR" + std::string(20, '-'));
  const auto State = Control().GetState();
  assert(State.at("owner") == "control");
  assert(State.at("startedUpdate") == Base + 1);
  assert(State.at("remainingUpdates") == 0);
  assert(State.at("pressed").empty());
}

void TestReplacementKeepsHeldInputAndReleasesTheRest() {
  Reset();
  Send({Press("D", 120), Press("LeftShift", 120)});
  Advance();
  assert(Control().GetState().at("pressed") == nlohmann::json({"D", "LeftShift"}));
  const auto Accepted = Send({Press("A", 2), Press("D", 1)});
  assert(Accepted.at("continued") == nlohmann::json({"D"}));
  assert(Accepted.at("updatesUntilIdle") == 3);
  Advance();
  assert(Phase(Keyboard(), EKey::A) == 'S');
  assert(Phase(Keyboard(), EKey::D) == 'P');
  assert(Phase(Keyboard(), EKey::LeftShift) == 'R');
  Advance();
  assert(Phase(Keyboard(), EKey::D) == 'R');

  assert(Send({}).at("updatesUntilIdle") == 1);
  Advance();
  assert(Phase(Keyboard(), EKey::A) == 'R');
  assert(Control().GetState().at("owner") == "control");
  assert(Send({}).at("updatesUntilIdle") == 0);
}

void TestLaterScheduleInTheSameUpdateWins() {
  Reset();
  Send({Press("W", 5)});
  Send({Press("Space", 1)});
  Advance();
  assert(Phase(Keyboard(), EKey::W) == '-');
  assert(Phase(Keyboard(), EKey::Space) == 'S');
}

void TestPhysicalKeyIsReleasedBeforeControlStarts() {
  Reset();
  Physical.Keys = {KEY_W};
  Advance();
  const auto Accepted = Send({Press("W", 3)});
  assert(Accepted.at("updatesUntilIdle") == 5);
  assert(Accepted.at("continued").empty());
  assert(Control().GetState().at("remainingUpdates") == 5);
  const uint64_t Base = LastUpdate;
  assert(Record(EKey::W, 6) == "RSPPR-");
  assert(Control().GetState().at("startedUpdate") == Base + 2);
}

void TestPhysicalInputIsIgnoredDuringControl() {
  Reset();
  Send({});
  Physical.Keys = {KEY_W};
  Physical.MousePosition = {100, 200};
  Physical.Wheel = 1.0f;
  Physical.GamepadButtons = {GAMEPAD_BUTTON_RIGHT_FACE_DOWN};
  Physical.LeftX = 1.0f;
  for (int Index = 0; Index < 3; ++Index) {
    Advance();
    assert(!InputManager::GetInstance().IsHoldingInput());
    assert(Mouse().GetMouseX() == 960 && Mouse().GetMouseY() == 540);
    assert(Mouse().GetAxis(MouseDevice::Wheel) == 0.0f);
    assert(Mouse().GetAxis(MouseDevice::MouseX) == 0.0f);
  }
}

void TestReleaseDeliversTheReleaseBeforePhysicalInput() {
  Reset();
  Send({Press("W", 10), Position(100, 200)});
  Advance();
  Physical.Keys = {KEY_W};
  Physical.MousePosition = {700, 800};
  Control().Release();
  assert(Control().GetState().at("owner") == "releasing");
  assert(Control().GetState().at("remainingUpdates") == 1);
  Advance();
  assert(Phase(Keyboard(), EKey::W) == 'R');
  assert(Control().GetState().at("owner") == "human");
  assert(Control().GetState().at("remainingUpdates") == 0);
  Advance();
  assert(Phase(Keyboard(), EKey::W) == 'S');
  assert(Mouse().GetMouseX() == 700 && Mouse().GetMouseY() == 800);
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 0.0f);
  assert(Mouse().GetAxis(MouseDevice::MouseY) == 0.0f);
  Physical.MousePosition = {710, 800};
  Advance();
  assert(Phase(Keyboard(), EKey::W) == 'P');
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 10.0f);
}

void TestReleaseBeforeAnyUpdateLeavesPhysicalInputUntouched() {
  Reset();
  Physical.Keys = {KEY_W};
  Advance();
  Send({Press("A", 5)});
  Control().Release();
  assert(Control().GetState().at("owner") == "human");
  assert(Record(EKey::W, 2) == "PP");
}

void TestSendWhileReleasingStartsAfterTheRelease() {
  Reset();
  Send({Press("W", 10)});
  Advance();
  Control().Release();
  assert(Send({Press("W", 1)}).at("updatesUntilIdle") == 3);
  assert(Record(EKey::W, 4) == "RSR-");
}

void TestAutomaticReleaseCountsOnlyRunningUpdatesAfterTheSchedule() {
  Reset();
  Send({Press("W", 1)});
  Physical.Keys = {KEY_A};
  Record(EKey::W, 2, false);
  Record(EKey::W, 3000, true);
  assert(Control().GetState().at("owner") == "control");
  assert(Record(EKey::A, 1799, false) == std::string(1799, '-'));
  assert(Control().GetState().at("owner") == "control");
  assert(Record(EKey::A, 3, false) == "-SP");
  assert(Control().GetState().at("owner") == "human");

  Reset();
  Send({});
  Record(EKey::A, 1799, false);
  Send({});
  Record(EKey::A, 1799, false);
  assert(Control().GetState().at("owner") == "control");
}

void TestLevelChangeDropsTheScheduleButKeepsControl() {
  Reset();
  Send({Press("W", 10), Press("Space", 1, 5)});
  Advance();
  ChangeLevel();
  assert(Control().GetState().at("remainingUpdates") == 1);
  assert(Record(EKey::W, 2) == "R-");
  assert(Record(EKey::Space, 10) == "----------");
  assert(Control().GetState().at("owner") == "control");

  Send({Press("W", 10)});
  ChangeLevel();
  assert(Record(EKey::W, 3) == "---");
  assert(Control().GetState().at("startedUpdate").is_null());
}

void TestPressedExcludesPhysicalInputBeforeTheFirstUpdate() {
  Reset();
  Physical.Keys = {KEY_A};
  Advance();
  const auto Accepted = Send({Press("W", 2)});
  assert(Accepted.at("continued").empty());
  auto State = Control().GetState();
  assert(State.at("owner") == "control");
  assert(State.at("pressed").empty());
  assert(State.at("remainingUpdates") == 4);
  Advance();
  State = Control().GetState();
  assert(Phase(Keyboard(), EKey::A) == 'R');
  assert(State.at("pressed").empty());
  Advance();
  assert(Control().GetState().at("pressed") == nlohmann::json({"W"}));
}

void TestLevelChangeRestartsTheIdleCountAndKeepsLaterSchedules() {
  Reset();
  Send({});
  Record(EKey::W, 1799, false);
  ChangeLevel();
  assert(Control().GetState().at("remainingUpdates") == 0);
  Record(EKey::W, 1799, false);
  assert(Control().GetState().at("owner") == "control");
  Advance(false);
  assert(Control().GetState().at("owner") == "human");

  Reset();
  Send({Press("W", 10)});
  Advance();
  ChangeLevel();
  assert(Send({Press("Space", 2)}).at("updatesUntilIdle") == 3);
  Control().DiscardScheduleOnLevelChange();
  assert(Record(EKey::Space, 4) == "SPR-");
}

void TestSourceCanBeDestroyedAfterReturningTheTurn() {
  Reset();
  auto Source = std::make_unique<ControlInputSource>(UpdateControl);
  const std::vector<FInputItem> Items = {Press("W", 10), Position(100, 200)};
  Source->Send(Items);
  Advance();
  assert(Phase(Keyboard(), EKey::W) == 'S');
  Source->Release();
  Source.reset();
  Physical.Keys = {KEY_W};
  Physical.MousePosition = {700, 800};
  assert(Record(EKey::W, 3) == "RSP");
  assert(Mouse().GetMouseX() == 700 && Mouse().GetMouseY() == 800);
}

void TestReleaseIsNotRepeatedWhenTheTurnReturnsDuringResize() {
  Reset();
  Physical.Keys = {KEY_W};
  Advance();
  Send({Press("A", 5)});
  Advance();
  assert(Phase(Keyboard(), EKey::W) == 'R');
  Control().Release();
  assert(Control().GetState().at("owner") == "human");
  assert(Record(EKey::W, 3, false, false) == "---");
  assert(Record(EKey::W, 2) == "SP");
}

void TestMouseStaysWhenControlReturnsWithoutAnUpdateDuringResize() {
  Reset();
  Send({Position(100, 200)});
  Advance();
  Control().Release();
  Send({Position(300, 400)});
  Control().Release();
  Advance(false, false);
  assert(Mouse().GetMouseX() == 100 && Mouse().GetMouseY() == 200);
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 0.0f);
  assert(Mouse().GetAxis(MouseDevice::MouseY) == 0.0f);
}

void TestLiveResizeAdvancesTheScheduleWithoutRepeatingEdges() {
  Reset();
  Send({Press("W", 2), Position(100, 100), Amount("MouseWheel", 2.0, 1)});
  Physical.Keys = {KEY_W};
  Advance(false, false);
  assert(Phase(Keyboard(), EKey::W) == 'S');
  assert(Mouse().GetAxis(MouseDevice::MouseX) == -860.0f);
  Advance(false, false);
  assert(Phase(Keyboard(), EKey::W) == 'P');
  assert(Mouse().GetAxis(MouseDevice::Wheel) == 2.0f);
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 0.0f);
  Control().Release();
  assert(Record(EKey::W, 3, false, false) == "R--");
  assert(Mouse().GetAxis(MouseDevice::Wheel) == 0.0f);
  assert(Record(EKey::W, 2) == "SP");
}

void TestMouseAndGamepadValues() {
  Reset();
  Physical.MousePosition = {5, 5};
  Advance();
  Send({
      Position(1919, 0),
      Position(1000, 1079, 2),
      Amount("MouseWheel", -1.5),
      Press("MouseLeft", 2),
      Press("GamepadSouth", 1),
      Amount("GamepadLeftX", -1.0),
      Amount("GamepadLeftY", 0.19),
      Amount("GamepadLeftTrigger", 0.25),
      Amount("GamepadLeftX", 0.6, 1),
  });
  Advance();
  assert(Mouse().GetMouseX() == 1919 && Mouse().GetMouseY() == 0);
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 959.0f);
  assert(Mouse().GetAxis(MouseDevice::Wheel) == -1.5f);
  assert(Phase(Mouse(), EMouseButton::Left) == 'S');
  assert(Phase(Gamepad(), EGamepadButton::South) == 'S');
  assert(Gamepad().GetAxis(static_cast<int>(AxisID::LeftX)) == -1.0f);
  assert(Gamepad().GetAxis(static_cast<int>(AxisID::LeftY)) == 0.0f);
  assert(Gamepad().GetAxis(static_cast<int>(AxisID::LeftTrigger)) == 0.25f);
  Advance();
  assert(Mouse().GetMouseX() == 1919);
  assert(Mouse().GetAxis(MouseDevice::Wheel) == 0.0f);
  assert(Gamepad().GetAxis(static_cast<int>(AxisID::LeftX)) > 0.49f);
  Advance();
  assert(Mouse().GetMouseX() == 1000 && Mouse().GetMouseY() == 1079);
  assert(Phase(Mouse(), EMouseButton::Left) == 'R');
  assert(Gamepad().GetAxis(static_cast<int>(AxisID::LeftX)) == 0.0f);
}

void TestStickInsideTheDeadzoneIsNotHeld() {
  const auto LeftX = [] { return Gamepad().GetAxis(static_cast<int>(AxisID::LeftX)); };
  const auto Tilt = [](double Value, int64_t Updates) {
    return FInputItem{.Input = "GamepadLeftX", .Updates = Updates, .Value = Value};
  };
  Reset();
  assert(Send({Tilt(0.8, 8)}).at("updatesUntilIdle") == 9);
  Advance();
  assert(LeftX() > 0.74f);
  assert(Control().GetState().at("pressed") == nlohmann::json({"GamepadLeftX"}));

  const auto Accepted = Send({Tilt(-0.1, 8)});
  assert(Accepted.at("continued").empty());
  assert(Accepted.at("updatesUntilIdle") == 8);
  Advance();
  assert(LeftX() == 0.0f);
  assert(Control().GetState().at("pressed").empty());
  assert(Control().GetState().at("remainingUpdates") == 7);
  assert(Send({}).at("updatesUntilIdle") == 0);

  Send({Tilt(0.1, 8)});
  Advance();
  Control().Release();
  assert(Control().GetState().at("owner") == "human");

  // 人のスティックも同じ遊びで判定し、傾きが届いていなければ離す更新を挟まない。
  Reset();
  Physical.LeftX = 0.1f;
  Advance();
  assert(Send({Press("W", 1)}).at("updatesUntilIdle") == 2);
  Reset();
  Physical.LeftX = 0.8f;
  Advance();
  assert(Send({Press("W", 1)}).at("updatesUntilIdle") == 3);
}

void TestInvalidSchedulesChangeNothing() {
  Reset();
  ExpectInvalid({Press("W"), Press("Jump")}, "inputs[1] 'Jump': unknown input name");
  ExpectInvalid({Press("Jump")}, "GamepadRightTrigger");
  ExpectInvalid({Press("W", 0)}, "updates must be between 1 and 1800");
  ExpectInvalid({Press("W", 1801)}, "updates must be between 1 and 1800");
  ExpectInvalid({Press("W", 1, -1)}, "at must be between 0 and 1799");
  ExpectInvalid({Press("W", 2, 1799)}, "at + updates");
  ExpectInvalid({Press("W", 5), Press("W", 1, 4)}, "more than once");
  ExpectInvalid({Press("W", 1, 5), Press("W", 5)}, "can start at 6");
  ExpectInvalid({Position(1920, 0)}, "x must be between 0 and 1919");
  ExpectInvalid({Position(0, -1)}, "y must be between 0 and 1079");
  ExpectInvalid({{.Input = "MousePosition", .X = 1}}, "x must be");
  ExpectInvalid({{.Input = "MousePosition", .Updates = 1, .X = 1, .Y = 1}}, "updates is not");
  ExpectInvalid({Position(1, 1), Position(2, 2)}, "more than once");
  ExpectInvalid({Amount("GamepadLeftX", 1.01)}, "between -1 and 1");
  ExpectInvalid({Amount("GamepadLeftTrigger", -0.1)}, "between 0 and 1");
  ExpectInvalid({Press("GamepadLeftX")}, "value is required");
  ExpectInvalid({Amount("W", 1.0)}, "value is not allowed");
  ExpectInvalid({Amount("MouseWheel", 1e300)}, "finite 32-bit");
  ExpectInvalid({{.Input = "W", .X = 1}}, "only for MousePosition");
  ExpectInvalid(std::vector<FInputItem>(1025, Press("W")), "more than 1024");

  Send({Press("W", 10)});
  Advance();
  ExpectInvalid({Press("Jump")}, "unknown input name");
  assert(Record(EKey::W, 1) == "P");
  assert(Send({Press("W", 1800)}).at("updatesUntilIdle") == 1801);
}

/// @brief 起動直後だけの動作なので、ほかのテストより先に実行する。
void TestFirstPhysicalMouseUpdateMeasuresFromTheRegisteredPosition() {
  Advance(false, false);
  assert(Mouse().GetMouseX() == 200 && Mouse().GetMouseY() == 100);
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 0.0f);
  Physical.MousePosition = {230, 90};
  Physical.MouseButtons = {MOUSE_BUTTON_LEFT};
  Advance(false);
  assert(Mouse().GetMouseX() == 230 && Mouse().GetMouseY() == 90);
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 30.0f);
  assert(Mouse().GetAxis(MouseDevice::MouseY) == -10.0f);
  assert(Phase(Mouse(), EMouseButton::Left) == 'S');
}

void TestPhysicalMouse() {
  Reset();
  const std::vector<std::pair<int, EMouseButton>> Buttons = {
      {MOUSE_BUTTON_LEFT, EMouseButton::Left},
      {MOUSE_BUTTON_RIGHT, EMouseButton::Right},
      {MOUSE_BUTTON_MIDDLE, EMouseButton::Middle},
  };
  for (const auto& [RaylibButton, Button] : Buttons) {
    std::string Phases;
    Physical.MouseButtons = {RaylibButton};
    for (int Index = 0; Index < 4; ++Index) {
      if (Index == 2) Physical.MouseButtons.clear();
      Advance();
      Phases += Phase(Mouse(), Button);
      for (const auto& [OtherRaylibButton, Other] : Buttons) {
        if (Other != Button) assert(Phase(Mouse(), Other) == '-');
      }
    }
    assert(Phases == "SPR-");
  }
  assert(InputManager::GetInstance().GetLastInputDevice() == EInputDeviceType::Mouse);

  Physical.Wheel = -2.5f;
  Advance();
  assert(Mouse().GetAxis(MouseDevice::Wheel) == -2.5f);
  Physical.Wheel = 0.0f;
  Advance();
  assert(Mouse().GetAxis(MouseDevice::Wheel) == 0.0f);

  // 仮想スクリーンは縦横比を保って中央に置かれる（960x740では倍率0.5、上下の余白が100）。
  Physical.ScreenWidth = 960;
  Physical.ScreenHeight = 740;
  Physical.MousePosition = {480, 370};
  Advance();
  assert(Mouse().GetMouseX() == 960 && Mouse().GetMouseY() == 540);
  Physical.MousePosition = {485, 360};
  Advance();
  assert(Mouse().GetMouseX() == 970 && Mouse().GetMouseY() == 520);
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 10.0f);
  assert(Mouse().GetAxis(MouseDevice::MouseY) == -20.0f);
  Advance();
  assert(Mouse().GetAxis(MouseDevice::MouseX) == 0.0f);
}

void TestPhysicalGamepad() {
  Reset();
  const std::vector<int> RaylibButtons = {
      GAMEPAD_BUTTON_RIGHT_FACE_DOWN,
      GAMEPAD_BUTTON_RIGHT_FACE_RIGHT,
      GAMEPAD_BUTTON_RIGHT_FACE_LEFT,
      GAMEPAD_BUTTON_RIGHT_FACE_UP,
      GAMEPAD_BUTTON_MIDDLE_RIGHT,
      GAMEPAD_BUTTON_MIDDLE_LEFT,
      GAMEPAD_BUTTON_LEFT_FACE_UP,
      GAMEPAD_BUTTON_LEFT_FACE_DOWN,
      GAMEPAD_BUTTON_LEFT_FACE_LEFT,
      GAMEPAD_BUTTON_LEFT_FACE_RIGHT,
      GAMEPAD_BUTTON_LEFT_TRIGGER_1,
      GAMEPAD_BUTTON_RIGHT_TRIGGER_1,
      GAMEPAD_BUTTON_LEFT_THUMB,
      GAMEPAD_BUTTON_RIGHT_THUMB,
  };
  assert(RaylibButtons.size() == static_cast<std::size_t>(EGamepadButton::Count));
  for (std::size_t Pressed = 0; Pressed < RaylibButtons.size(); ++Pressed) {
    Physical.GamepadButtons = {RaylibButtons[Pressed]};
    Advance();
    for (std::size_t Index = 0; Index < RaylibButtons.size(); ++Index) {
      assert(Gamepad().GetPressing(static_cast<int>(Index)) == (Index == Pressed));
    }
  }
  assert(InputManager::GetInstance().GetLastInputDevice() == EInputDeviceType::Gamepad);

  const auto Axis = [](AxisID Id) { return Gamepad().GetAxis(static_cast<int>(Id)); };
  Physical.GamepadButtons = {GAMEPAD_BUTTON_RIGHT_FACE_DOWN};
  Physical.LeftX = 1.0f;
  Physical.OtherAxes = {
      {GAMEPAD_AXIS_LEFT_Y, -1.0f},
      {GAMEPAD_AXIS_RIGHT_X, 0.19f},
      {GAMEPAD_AXIS_RIGHT_Y, -0.6f},
      {GAMEPAD_AXIS_LEFT_TRIGGER, 1.0f},
      {GAMEPAD_AXIS_RIGHT_TRIGGER, 0.0f},
  };
  Advance();
  assert(Axis(AxisID::LeftX) == 1.0f);
  assert(Axis(AxisID::LeftY) == -1.0f);
  assert(Axis(AxisID::RightX) == 0.0f);
  assert(Axis(AxisID::RightY) > -0.51f && Axis(AxisID::RightY) < -0.49f);
  assert(Axis(AxisID::LeftTrigger) == 1.0f);
  assert(Axis(AxisID::RightTrigger) == 0.5f);
  assert(InputManager::GetInstance().IsHoldingInput());

  Advance();
  assert(Phase(Gamepad(), EGamepadButton::South) == 'P');
  Physical.GamepadConnected = false;
  Advance();
  assert(Phase(Gamepad(), EGamepadButton::South) == 'R');
  for (int Id = 0; Id < 6; ++Id) assert(Gamepad().GetAxis(Id) == 0.0f);
  assert(!InputManager::GetInstance().IsHoldingInput());
  Advance();
  assert(Phase(Gamepad(), EGamepadButton::South) == '-');
  Physical.GamepadConnected = true;
  Advance();
  assert(Phase(Gamepad(), EGamepadButton::South) == 'S');
}

void TestWithoutControlThePhysicalInputIsUnchanged() {
  Reset();
  Physical.Keys = {KEY_W};
  assert(Record(EKey::W, 2) == "SP");
  Physical.Keys.clear();
  assert(Record(EKey::W, 2, false, false) == "PP");
  assert(Record(EKey::W, 2) == "R-");
}
}  // namespace

int main() {
  Physical.MousePosition = {200, 100};
  InputManager& Input = InputManager::GetInstance();
  Input.AddDevice(std::make_unique<KeyboardDevice>());
  Input.AddDevice(std::make_unique<MouseDevice>());
  Input.AddDevice(std::make_unique<GamepadDevice>());

  TestFirstPhysicalMouseUpdateMeasuresFromTheRegisteredPosition();
  TestPhysicalMouse();
  TestPhysicalGamepad();
  TestWithoutControlThePhysicalInputIsUnchanged();
  TestScheduleProducesEachEdgeOnce();
  TestReplacementKeepsHeldInputAndReleasesTheRest();
  TestLaterScheduleInTheSameUpdateWins();
  TestPhysicalKeyIsReleasedBeforeControlStarts();
  TestPhysicalInputIsIgnoredDuringControl();
  TestReleaseDeliversTheReleaseBeforePhysicalInput();
  TestReleaseBeforeAnyUpdateLeavesPhysicalInputUntouched();
  TestSendWhileReleasingStartsAfterTheRelease();
  TestAutomaticReleaseCountsOnlyRunningUpdatesAfterTheSchedule();
  TestLevelChangeDropsTheScheduleButKeepsControl();
  TestPressedExcludesPhysicalInputBeforeTheFirstUpdate();
  TestLevelChangeRestartsTheIdleCountAndKeepsLaterSchedules();
  TestSourceCanBeDestroyedAfterReturningTheTurn();
  TestReleaseIsNotRepeatedWhenTheTurnReturnsDuringResize();
  TestMouseStaysWhenControlReturnsWithoutAnUpdateDuringResize();
  TestLiveResizeAdvancesTheScheduleWithoutRepeatingEdges();
  TestMouseAndGamepadValues();
  TestStickInsideTheDeadzoneIsNotHeld();
  TestInvalidSchedulesChangeNothing();
  return 0;
}
