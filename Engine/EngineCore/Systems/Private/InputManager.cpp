#include "InputManager.h"

#include <cstdint>
#include <optional>

#include "HumanInputSource.h"

namespace {
constexpr uint64_t HumanTurn = 0;
}

struct InputManager::Impl {
  bool HasTurnChanged() const { return Turn != LastReadTurn; }
  bool NeedsRelease() const { return HasTurnChanged() && LastState.IsHolding(); }

  void ReturnToHuman() {
    ControlSource = nullptr;
    Turn = HumanTurn;
  }

  void Deliver(const FInputState& State) {
    LastState = State;
    for (auto& Device : Devices) {
      Device->Update(State);
      if (Device->HasInputThisFrame()) LastInputDevice = Device->GetDeviceType();
    }
  }

  void DeliverReleased() {
    FInputState Released;
    if (ControlSource == nullptr) {
      Released.MouseX = LastState.MouseX;
      Released.MouseY = LastState.MouseY;
    }
    LastReadTurn.reset();
    Deliver(Released);
  }

  std::vector<std::unique_ptr<InputDevice>> Devices;
  EInputDeviceType LastInputDevice = EInputDeviceType::None;
  HumanInputSource HumanSource;
  IInputSource* ControlSource = nullptr;  ///< 人の番ならnullptr
  uint64_t Turn = HumanTurn;              ///< 今の番。人以外が番を取るたびに新しい番号になる
  uint64_t NextTurn = HumanTurn + 1;
  std::optional<uint64_t> LastReadTurn = HumanTurn;  ///< 離しただけのときは空
  FInputState LastState;
};

InputManager& InputManager::GetInstance() {
  static InputManager Instance;
  return Instance;
}

InputManager::InputManager() : ImplPtr(new Impl()) {}

InputManager::~InputManager() { delete ImplPtr; }

void InputManager::AddDevice(std::unique_ptr<InputDevice> Device) {
  if (Device->GetDeviceType() == EInputDeviceType::Mouse) {
    // 最初の更新の前から、今のマウス位置を返せるようにする。
    ImplPtr->HumanSource.Restart();
    const FInputState Current = ImplPtr->HumanSource.Read().State;
    ImplPtr->LastState.MouseX = Current.MouseX;
    ImplPtr->LastState.MouseY = Current.MouseY;
    Device->Update(ImplPtr->LastState);
  }
  ImplPtr->Devices.push_back(std::move(Device));
}

std::vector<InputDevice*> InputManager::GetDevices() const {
  std::vector<InputDevice*> Result;
  Result.reserve(ImplPtr->Devices.size());
  for (const auto& Device : ImplPtr->Devices) {
    Result.push_back(Device.get());
  }
  return Result;
}

void InputManager::Update(bool CanReadHumanInput) {
  if (ImplPtr->NeedsRelease()) {
    ImplPtr->DeliverReleased();
    return;
  }
  const bool IsHumanTurn = ImplPtr->ControlSource == nullptr;
  if (IsHumanTurn && !CanReadHumanInput) {
    if (ImplPtr->HasTurnChanged()) ImplPtr->DeliverReleased();
    return;
  }
  IInputSource& Source = IsHumanTurn ? ImplPtr->HumanSource : *ImplPtr->ControlSource;
  if (ImplPtr->HasTurnChanged()) Source.Restart();
  const FInputRead Read = Source.Read();
  ImplPtr->LastReadTurn = ImplPtr->Turn;
  ImplPtr->Deliver(Read.State);
  if (Read.ReturnToHuman) ImplPtr->ReturnToHuman();
}

void InputManager::UseSource(IInputSource& Source) {
  if (ImplPtr->ControlSource == &Source) return;
  ImplPtr->ControlSource = &Source;
  ImplPtr->Turn = ImplPtr->NextTurn++;
}

void InputManager::ReturnToHuman(const IInputSource& Source) {
  if (ImplPtr->ControlSource == &Source) ImplPtr->ReturnToHuman();
}

FInputTurn InputManager::GetTurn(const IInputSource& Source) const {
  return {
      .Active = ImplPtr->ControlSource == &Source,
      .LastFromControl = ImplPtr->LastReadTurn && *ImplPtr->LastReadTurn != HumanTurn,
      .NeedsRelease = ImplPtr->NeedsRelease(),
      .LastState = ImplPtr->LastState,
  };
}

bool InputManager::IsHoldingInput() const { return ImplPtr->LastState.IsHolding(); }

EInputDeviceType InputManager::GetLastInputDevice() const { return ImplPtr->LastInputDevice; }

bool InputManager::IsLastInputDevice(EInputDeviceType DeviceType) const {
  return ImplPtr->LastInputDevice == DeviceType;
}
