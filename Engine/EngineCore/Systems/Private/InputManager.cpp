#include "InputManager.h"

#include <algorithm>

#include "ControlInput.h"

struct InputManager::Impl {
  std::vector<std::unique_ptr<InputDevice>> Devices;
  EInputDeviceType LastInputDevice = EInputDeviceType::None;
  FControlInput ControlInput;
};

InputManager& InputManager::GetInstance() {
  static InputManager Instance;
  return Instance;
}

InputManager::InputManager() : ImplPtr(new Impl()) {}

InputManager::~InputManager() { delete ImplPtr; }

void InputManager::AddDevice(std::unique_ptr<InputDevice> Device) {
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

void InputManager::Update(const FInputUpdateContext& Context) {
  const FInputState* ControlState = ImplPtr->ControlInput.Advance(Context);
  if (ControlState == nullptr && !Context.CanReadPhysicalInput) return;
  for (auto& Device : ImplPtr->Devices) {
    if (ControlState != nullptr) {
      Device->UpdateFromControl(*ControlState);
    } else {
      Device->Update();
    }
    if (Device->HasInputThisFrame()) {
      ImplPtr->LastInputDevice = Device->GetDeviceType();
    }
  }
}

void InputManager::OnLevelChanged() { ImplPtr->ControlInput.Clear(); }

bool InputManager::IsHoldingInput() const {
  return std::ranges::any_of(ImplPtr->Devices, &InputDevice::IsHoldingInput);
}

FControlInput& InputManager::GetControlInput() { return ImplPtr->ControlInput; }

EInputDeviceType InputManager::GetLastInputDevice() const { return ImplPtr->LastInputDevice; }

bool InputManager::IsLastInputDevice(EInputDeviceType DeviceType) const {
  return ImplPtr->LastInputDevice == DeviceType;
}
