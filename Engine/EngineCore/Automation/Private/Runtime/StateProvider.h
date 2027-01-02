#pragma once

#include <functional>
#include <nlohmann/json.hpp>

#include "World/WorldTypes.h"

class ControlInputSource;

using FAutomationStateProvider = std::function<nlohmann::json()>;

FAutomationStateProvider CreateAutomationStateProvider(
    FAutomationWorldStateProvider WorldStateProvider, const ControlInputSource& ControlInput
);
