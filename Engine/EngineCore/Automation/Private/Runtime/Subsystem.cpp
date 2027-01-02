#include <exception>
#include <memory>
#include <utility>

#include "Application.h"
#include "AutomationSubsystem.h"
#include "Http/Controllers/Controllers.h"
#include "Http/HttpServer.h"
#include "Log.h"
#include "Registration/RegistrationStore.h"
#include "Registry/ActorMethodRegistry.h"
#include "Registry/ComponentMethodRegistry.h"
#include "Registry/SystemCommandRegistry.h"
#include "Runtime/BuiltInCommands.h"
#include "Runtime/CommandQueue.h"
#include "Runtime/ControlInputSource.h"
#include "Runtime/ControlRegistration.h"
#include "Runtime/StateProvider.h"
#include "World/DiscoveryService.h"
#include "World/WorldService.h"

struct FAutomationSubsystem::FImpl {
  bool Initialize(const FAutomationConfig& Config) {
    Shutdown();
    if (!Config.Enabled) {
      M_LOG(Log, "Automation disabled.");
      return true;
    }

    ControlInput = std::make_unique<ControlInputSource>(*Application::GetUpdateControl());
    if (!CreateRegistries()) {
      Shutdown();
      return false;
    }

    CommandQueue = std::make_unique<FAutomationCommandQueue>();
    CaptureQueue = std::make_unique<FAutomationCommandQueue>();
    WorldAdapter = std::make_unique<FAutomationWorldService>();
    FAutomationDiscoveryService DiscoveryAdapter;
    HttpRequestExecutor = std::make_unique<FAutomationHttpRequestExecutor>(*CommandQueue, Config);
    WorldController = std::make_unique<FAutomationWorldController>(
        *HttpRequestExecutor,
        *CommandQueue,
        CreateAutomationStateProvider(WorldAdapter->CreateWorldStateProvider(), *ControlInput),
        WorldAdapter->CreateActorListProvider(),
        WorldAdapter->CreateActorProvider(),
        WorldAdapter->CreateActorComponentListProvider(),
        WorldAdapter->CreateSpawnActorProvider(),
        WorldAdapter->CreateDestroyActorProvider(),
        WorldAdapter->CreateTransformProvider()
    );
    DiscoveryController = std::make_unique<FAutomationDiscoveryController>(
        *HttpRequestExecutor,
        *CommandQueue,
        *MethodRegistry,
        DiscoveryAdapter.CreateActorClassListProvider(),
        DiscoveryAdapter.CreateLevelListProvider(),
        DiscoveryAdapter.CreateActorClassExistsProvider()
    );
    InvocationController = std::make_unique<FAutomationInvocationController>(
        *HttpRequestExecutor,
        *CommandQueue,
        *MethodRegistry,
        WorldAdapter->CreateActorResolver(),
        *ComponentMethodRegistry,
        WorldAdapter->CreateComponentResolver()
    );
    SystemController = std::make_unique<FAutomationSystemController>(
        *HttpRequestExecutor, *CommandQueue, *SystemCommandRegistry
    );
    LogController = std::make_unique<FAutomationLogController>(*HttpRequestExecutor, *CommandQueue);
    ScreenshotController =
        std::make_unique<FAutomationScreenshotController>(*HttpRequestExecutor, *CaptureQueue);
    HttpServer = std::make_unique<FAutomationHttpServer>(
        Config,
        FAutomationHttpControllers{
            *WorldController,
            *DiscoveryController,
            *InvocationController,
            *SystemController,
            *LogController,
            *ScreenshotController
        }
    );
    if (!HttpServer->Start()) {
      M_LOG(Log, "Automation server startup failed; the engine will continue without Automation.");
      Shutdown();
      return false;
    }
    ControlRegistration = std::make_unique<FAutomationControlRegistration>();
    if (!ControlRegistration->Create(HttpServer->GetPort())) {
      M_LOG(
          Log,
          "Automation control registration failed; the engine will continue without Automation."
      );
      Shutdown();
      return false;
    }
    return true;
  }

  bool CreateRegistries() {
    MethodRegistry = std::make_unique<FAutomationActorMethodRegistry>();
    ComponentMethodRegistry = std::make_unique<FAutomationComponentMethodRegistry>();
    try {
      FAutomationRegistrationStore::Get().RegisterAll(*MethodRegistry, *ComponentMethodRegistry);
    } catch (const std::exception& Exception) {
      M_LOG(Log, "Automation method registration failed: {}", Exception.what());
      return false;
    } catch (...) {
      M_LOG(Log, "Automation method registration failed with an unknown exception.");
      return false;
    }

    SystemCommandRegistry = std::make_unique<FAutomationSystemCommandRegistry>();
    try {
      RegisterAutomationBuiltInCommands(*SystemCommandRegistry, *ControlInput);
      SystemCommandRegistry->Freeze();
    } catch (const std::exception& Exception) {
      M_LOG(Log, "Automation system command registration failed: {}", Exception.what());
      return false;
    } catch (...) {
      M_LOG(Log, "Automation system command registration failed with an unknown exception.");
      return false;
    }
    return true;
  }

  void Update() {
    if (CommandQueue) {
      // 切り替えの後に届いた予定を消さないよう、コマンドより先に確かめる。
      ControlInput->DiscardScheduleOnLevelChange();
      CommandQueue->ProcessCommands();
    }
  }

  void Shutdown() {
    if (HttpServer) {
      HttpServer->StopAcceptingRequests();
    }
    if (ControlRegistration) {
      ControlRegistration->Remove();
    }
    for (FAutomationCommandQueue* Queue : {CommandQueue.get(), CaptureQueue.get()}) {
      if (Queue == nullptr) continue;
      Queue->StopAcceptingCommands();
      Queue->CancelAll(EAutomationErrorCode::EngineShuttingDown, "The engine is shutting down.");
    }
    if (HttpServer) {
      HttpServer->Stop();
    }
    if (ControlInput) ControlInput->Release();

    HttpServer.reset();
    ControlRegistration.reset();
    ScreenshotController.reset();
    LogController.reset();
    SystemController.reset();
    InvocationController.reset();
    DiscoveryController.reset();
    WorldController.reset();
    HttpRequestExecutor.reset();
    WorldAdapter.reset();
    SystemCommandRegistry.reset();
    ControlInput.reset();
    FAutomationRegistrationStore::Get().Detach();
    ComponentMethodRegistry.reset();
    MethodRegistry.reset();
    CaptureQueue.reset();
    CommandQueue.reset();
  }

  std::unique_ptr<ControlInputSource> ControlInput;
  std::unique_ptr<FAutomationCommandQueue> CommandQueue;
  // 変更系のコマンドはフレームの途中で処理されるため、撮影だけは別のキューで描き終えた後に処理する。
  std::unique_ptr<FAutomationCommandQueue> CaptureQueue;
  std::unique_ptr<FAutomationActorMethodRegistry> MethodRegistry;
  std::unique_ptr<FAutomationComponentMethodRegistry> ComponentMethodRegistry;
  std::unique_ptr<FAutomationSystemCommandRegistry> SystemCommandRegistry;
  std::unique_ptr<FAutomationWorldService> WorldAdapter;
  std::unique_ptr<FAutomationHttpRequestExecutor> HttpRequestExecutor;
  std::unique_ptr<FAutomationWorldController> WorldController;
  std::unique_ptr<FAutomationDiscoveryController> DiscoveryController;
  std::unique_ptr<FAutomationInvocationController> InvocationController;
  std::unique_ptr<FAutomationSystemController> SystemController;
  std::unique_ptr<FAutomationLogController> LogController;
  std::unique_ptr<FAutomationScreenshotController> ScreenshotController;
  std::unique_ptr<FAutomationHttpServer> HttpServer;
  std::unique_ptr<FAutomationControlRegistration> ControlRegistration;
};

FAutomationSubsystem::FAutomationSubsystem() : ImplPtr(std::make_unique<FImpl>()) {}

FAutomationSubsystem::~FAutomationSubsystem() { Shutdown(); }

bool FAutomationSubsystem::Initialize(const FAutomationConfig& Config) {
  return ImplPtr->Initialize(Config);
}

void FAutomationSubsystem::Update() { ImplPtr->Update(); }

void FAutomationSubsystem::UpdateCaptures() {
  if (ImplPtr->CaptureQueue) ImplPtr->CaptureQueue->ProcessCommands();
}

void FAutomationSubsystem::Shutdown() {
  if (ImplPtr) {
    ImplPtr->Shutdown();
  }
}

bool FAutomationSubsystem::IsRunning() const {
  return ImplPtr && ImplPtr->HttpServer && ImplPtr->HttpServer->IsRunning();
}
