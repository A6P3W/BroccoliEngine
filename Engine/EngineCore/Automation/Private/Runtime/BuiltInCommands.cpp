#include "BuiltInCommands.h"

#include <optional>
#include <string_view>

#include "Application.h"
#include "ControlInputSource.h"
#include "NetworkTypes.h"
#include "Registration/SystemCommandBinding.h"
#include "Registry/SystemCommandRegistry.h"
#include "SceneManager.h"
#include "World.h"

namespace {
nlohmann::json SetSimulationState(std::string_view CommandName, bool Simulating) {
  World* CurrentWorld = SceneManager::GetInstance().GetCurrentScene();
  if (!CurrentWorld || CurrentWorld->IsTearingDown()) {
    return nlohmann::json{
        {"commandName", CommandName},
        {"worldAvailable", false},
        {"changed", false},
        {"simulating", false}
    };
  }

  const bool Changed = CurrentWorld->IsSimulating() != Simulating;
  CurrentWorld->SetSimulating(Simulating);
  M_LOG(
      Log,
      "Automation system command state changed: command={} changed={} simulating={}",
      CommandName,
      Changed,
      Simulating
  );
  return nlohmann::json{
      {"commandName", CommandName},
      {"worldAvailable", true},
      {"changed", Changed},
      {"simulating", Simulating}
  };
}

template <class T>
std::optional<T> GetOptional(const nlohmann::json& Object, const char* Name) {
  const auto Found = Object.find(Name);
  return Found == Object.end() ? std::nullopt : std::optional<T>(Found->get<T>());
}

nlohmann::json SendInput(ControlInputSource& ControlInput, const nlohmann::json& Arguments) {
  if (Application::IsEditorScreenActive()) {
    return MakeAutomationError(
        EAutomationErrorCode::Conflict,
        "The Editor screen does not accept input. Open a game level first, for example with "
        "open_level_by_path."
    );
  }
  std::vector<FInputItem> Items;
  for (const nlohmann::json& Item : Arguments.at("inputs")) {
    Items.push_back({
        .Input = Item.at("input").get<std::string>(),
        .At = Item.value("at", int64_t{0}),
        .Updates = GetOptional<int64_t>(Item, "updates"),
        .Value = GetOptional<double>(Item, "value"),
        .X = GetOptional<int64_t>(Item, "x"),
        .Y = GetOptional<int64_t>(Item, "y"),
    });
  }
  return ControlInput.Send(Items);
}

void RegisterInputCommands(
    FAutomationSystemCommandRegistry& Registry, ControlInputSource& ControlInput
) {
  FAutomationSystemCommandDescriptor SendDescriptor;
  SendDescriptor.Name = "send_input";
  SendDescriptor.Description =
      "Replace the remaining input schedule. Each input is held for a number of Engine updates and "
      "then released.";
  SendDescriptor.InputSchema = {
      {"type", "object"},
      {"properties",
       {{"inputs",
         {{"type", "array"},
          {"description", "Inputs to schedule. An empty array releases everything."},
          {"items",
           {{"type", "object"},
            {"properties",
             {{"input",
               {{"type", "string"},
                {"description", "Input name such as W, MousePosition or GamepadSouth."}}},
              {"at",
               {{"type", "integer"},
                {"description", "Updates to wait before the input starts (default: 0)."}}},
              {"updates",
               {{"type", "integer"},
                {"description", "Updates to hold a key, a button or an axis (default: 1)."}}},
              {"value",
               {{"type", "number"},
                {"description", "Stick (-1 to 1), trigger (0 to 1) or MouseWheel amount."}}},
              {"x", {{"type", "integer"}, {"description", "MousePosition X (0 to 1919)."}}},
              {"y", {{"type", "integer"}, {"description", "MousePosition Y (0 to 1079)."}}}}},
            {"required", {"input"}},
            {"additionalProperties", false}}}}}}},
      {"required", {"inputs"}},
      {"additionalProperties", false}
  };
  SendDescriptor.Handler = [&ControlInput](const nlohmann::json& Arguments) {
    return SendInput(ControlInput, Arguments);
  };
  AutomationHelper::Detail::RegisterSystemCommandDescriptor(Registry, std::move(SendDescriptor));
  AutomationHelper::RegisterSystemCommand(
      Registry,
      "release_input",
      "Drop the input schedule, release everything and return the input to the player.",
      [&ControlInput] {
        ControlInput.Release();
        return ControlInput.GetState();
      }
  );
}
}  // namespace

void RegisterAutomationBuiltInCommands(
    FAutomationSystemCommandRegistry& Registry, ControlInputSource& ControlInput
) {
  AutomationHelper::RegisterSystemCommand(
      Registry, "stop_engine_update", "Stop Engine updates at an update boundary.", [] {
        return Application::GetUpdateControl()->Stop();
      }
  );
  AutomationHelper::RegisterSystemCommand(
      Registry, "start_engine_update", "Resume automatic Engine updates.", [] {
        return Application::GetUpdateControl()->Start();
      }
  );
  FAutomationSystemCommandDescriptor StepDescriptor;
  StepDescriptor.Name = "step_engine_update";
  StepDescriptor.Description = "Run count Engine updates with fixed delta time.";
  StepDescriptor.InputSchema = {
      {"type", "object"},
      {"properties", {{"count", {{"type", "integer"}, {"minimum", 1}, {"maximum", 1000000}}}}},
      {"required", {"count"}},
      {"additionalProperties", false}
  };
  StepDescriptor.Handler = [](const nlohmann::json& Arguments) {
    return Application::GetUpdateControl()->Step(Arguments.at("count").get<uint32_t>());
  };
  AutomationHelper::Detail::RegisterSystemCommandDescriptor(Registry, std::move(StepDescriptor));
  AutomationHelper::RegisterSystemCommand(
      Registry,
      "operation_status",
      "Query a retained asynchronous operation.",
      [](std::string OperationId) {
        return Application::GetUpdateControl()->GetOperation(OperationId);
      },
      AutomationParam<std::string>("operationId", "Operation ID returned at acceptance.")
  );
  RegisterInputCommands(Registry, ControlInput);
  AutomationHelper::RegisterSystemCommand(
      Registry, "start_simulation", "Start world simulation.", [] {
        return SetSimulationState("start_simulation", true);
      }
  );
  AutomationHelper::RegisterSystemCommand(
      Registry,
      "stop_simulation",
      "Stop world simulation while keeping world updates available.",
      [] { return SetSimulationState("stop_simulation", false); }
  );
  AutomationHelper::RegisterSystemCommand(
      Registry, "quit_game", "Request normal game shutdown.", [] {
        Application::QuitGame();
        return nlohmann::json{{"quitting", true}};
      }
  );
  AutomationHelper::RegisterSystemCommand(
      Registry,
      "open_level_by_id",
      "Queue a registered level to open by scene ID.",
      [](FNetworkSceneId SceneId, std::optional<std::string> AfterUpdate) {
        auto* Control = Application::GetUpdateControl();
        const std::string After = AfterUpdate.value_or("preserve");
        if (After != "preserve" && After != "stop" && After != "run") {
          return MakeAutomationError(EAutomationErrorCode::InvalidArgument, "Invalid afterUpdate.");
        }
        if (!Control || !Control->CanOpenLevel()) {
          return MakeAutomationError(
              EAutomationErrorCode::Conflict,
              "Level transitions require a running Engine with no active operation."
          );
        }
        SceneManager& Manager = SceneManager::GetInstance();
        World* CurrentWorld = Manager.GetCurrentScene();
        const bool Queued = CurrentWorld ? CurrentWorld->ServerTravel(SceneId)
                                         : Manager.OpenLevelById(SceneId, ENetMode::Standalone);
        if (!Queued)
          return MakeAutomationError(
              EAutomationErrorCode::InvalidArgument, "Level could not be queued."
          );
        auto Result = Control->TrackLevel(Manager.GetPendingRequestId(), After);
        Result.update(
            {{"commandName", "open_level_by_id"}, {"sceneId", SceneId}, {"queued", true}}
        );
        return Result;
      },
      AutomationParam<FNetworkSceneId>("sceneId", "Registered scene ID."),
      AutomationOptionalParam<std::string>("afterUpdate", "preserve, stop, or run after loading.")
  );
  AutomationHelper::RegisterSystemCommand(
      Registry,
      "open_level_by_path",
      "Queue a level to open by file path.",
      [](std::string LevelPath, std::optional<std::string> AfterUpdate) {
        auto* Control = Application::GetUpdateControl();
        const std::string After = AfterUpdate.value_or("preserve");
        if (After != "preserve" && After != "stop" && After != "run") {
          return MakeAutomationError(EAutomationErrorCode::InvalidArgument, "Invalid afterUpdate.");
        }
        if (!Control || !Control->CanOpenLevel()) {
          return MakeAutomationError(
              EAutomationErrorCode::Conflict,
              "Level transitions require a running Engine with no active operation."
          );
        }
        SceneManager& Manager = SceneManager::GetInstance();
        World* CurrentWorld = Manager.GetCurrentScene();
        const bool Queued = CurrentWorld ? CurrentWorld->ServerTravel(LevelPath)
                                         : Manager.OpenLevelByPath(LevelPath, ENetMode::Standalone);
        if (!Queued)
          return MakeAutomationError(
              EAutomationErrorCode::InvalidArgument, "Level could not be queued."
          );
        auto Result = Control->TrackLevel(Manager.GetPendingRequestId(), After);
        Result.update(
            {{"commandName", "open_level_by_path"}, {"levelPath", LevelPath}, {"queued", true}}
        );
        return Result;
      },
      AutomationParam<std::string>("levelPath", "Level file path."),
      AutomationOptionalParam<std::string>("afterUpdate", "preserve, stop, or run after loading.")
  );
}
