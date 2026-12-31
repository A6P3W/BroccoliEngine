#include "StateProvider.h"

#include "Application.h"
#include "ControlInput.h"
#include "InputManager.h"

FAutomationStateProvider CreateAutomationStateProvider(
    FAutomationWorldStateProvider WorldStateProvider
) {
  return [WorldStateProvider = std::move(WorldStateProvider)]() {
    const FAutomationWorldStateSnapshot WorldState = WorldStateProvider();
    nlohmann::json State = {
        {"sceneName", WorldState.SceneName},
        {"fps", WorldState.Fps},
        {"simulating", WorldState.Simulating},
        {"worldAvailable", WorldState.WorldAvailable},
        {"actorCount", WorldState.ActorCount},
        {"physics3DAvailable", WorldState.Physics3DAvailable},
        {"physics3DBodyCount", WorldState.Physics3DBodyCount},
        {"input", InputManager::GetInstance().GetControlInput().GetState()}
    };
    if (const auto* Control = Application::GetUpdateControl()) State.update(Control->GetState());
    return State;
  };
}
