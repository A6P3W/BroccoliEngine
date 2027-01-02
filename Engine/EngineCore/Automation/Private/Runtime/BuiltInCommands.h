#pragma once

class ControlInputSource;
class FAutomationSystemCommandRegistry;

void RegisterAutomationBuiltInCommands(
    FAutomationSystemCommandRegistry& Registry, ControlInputSource& ControlInput
);
