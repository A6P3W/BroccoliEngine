#pragma once
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <variant>
#include <vector>

#include "BroccoliEngineAPI.h"
#include "Color.h"
#include "Geometry2D.h"
#include "RenderTypes.h"
#include "UMath.h"

struct GraphData {
  FVector2D Location;
  FRotator Rotation;
  FScale Scale;
  int Handle = 0;
  FColor Tint = FColor::White;
};
struct BoxData {
  FVector2D Location;
  FVector2D WidthHeight;
  FRotator Rotation;
  FColor Color;
  bool Fill;
};
struct TextData {
  FVector2D Location;
  std::string Text;
  FColor Color;
  int Handle = 0;
};
struct LineData {
  FVector2D StartLocation;
  FVector2D EndLocation;
  FColor Color;
};
struct CircleData {
  FVector2D Location;
  float Radius;
  FColor Color;
  bool Fill;
};
struct RectGraphData {
  FVector2D DestLocation;
  FVector2D SrcLocation;
  FVector2D SrcSize;
  int Handle = 0;
  FColor Tint = FColor::White;
};
struct CubeRenderData {
  FTransform3D Transform;
  FColor Color;
  bool Fill = true;
};
struct SphereRenderData {
  FVector3D Center;
  float Radius = 0.5f;
  FColor Color;
  bool Fill = true;
};
struct Line3DRenderData {
  FVector3D Start;
  FVector3D End;
  FColor Color;
};
struct StaticMeshRenderData {
  FTransform3D Transform;
  int ModelHandle = 0;
  FColor Tint = FColor::White;
  int MaterialHandle = 0;
};
struct FDirectionalLightRenderData {
  FVector3D Direction{0.0f, -1.0f, 0.0f};
  FColor Color = FColor::White;
  float Intensity = 1.0f;
};
struct Sprite3DRenderData {
  FTransform3D Transform;
  FVector2D Size;
  FVector2D Pivot;
  float RotationDegrees = 0.0f;
  int TextureHandle = 0;
  FColor Tint = FColor::White;
  ESpriteBillboardMode BillboardMode = ESpriteBillboardMode::None;
};

struct GridRenderData {
  int Slices = 20;
  float Spacing = 1.0f;
  EGridPlane Plane = EGridPlane::XZ;
};
using RenderCommand3DData = std::variant<
    CubeRenderData,
    SphereRenderData,
    Line3DRenderData,
    StaticMeshRenderData,
    GridRenderData,
    Sprite3DRenderData>;
struct RenderCommand3D {
  ERenderLayer3D Layer = ERenderLayer3D::World;
  RenderCommand3DData Data;
  bool EditorOnly = false;
};

// Variant でまとめる
using RenderCommandData =
    std::variant<GraphData, BoxData, TextData, LineData, CircleData, RectGraphData>;

struct RenderCommon {
  int priority = 0;
  int alpha = 255;
  RenderSpace space = RenderSpace::World;
};

struct RenderCommand {
  RenderCommon common;
  RenderCommandData data;
  bool EditorOnly = false;
};

class MCamera2DComponent;
class MCamera3DComponent;
struct FRenderContext;
class RenderSystemImpl;

class BROCCOLI_ENGINE_API RenderSystem {
 public:
  RenderSystem();
  ~RenderSystem();
  RenderSystem(const RenderSystem&) = delete;
  RenderSystem& operator=(const RenderSystem&) = delete;
  static RenderSystem& GetInstance();

  void SubmitLine(
      FVector2D Start, FVector2D End, const FColor& Color, RenderSpace Space, int Priority
  );
  void SubmitBox(
      FVector2D Location,
      FVector2D WidthHeight,
      FRotator Rotation,
      const FColor& Color,
      bool Fill,
      RenderSpace Space,
      int Priority
  );
  void SubmitCircle(
      FVector2D Location,
      float Radius,
      const FColor& Color,
      bool Fill,
      RenderSpace Space,
      int Priority
  );
  void SubmitText(
      FVector2D Location,
      const std::string& Text,
      int Handle,
      const FColor& Color,
      RenderSpace Space,
      int Priority
  );
  void SubmitGraph(
      FVector2D Location,
      int Handle,
      FScale Scale,
      FRotator Rotation,
      RenderSpace Space,
      int Priority,
      int Alpha = 255,
      const FColor& Tint = FColor::White
  );
  void SubmitRectGraph(
      FVector2D Dest,
      FVector2D SrcLoc,
      FVector2D SrcSize,
      int Handle,
      RenderSpace Space,
      int Priority,
      int Alpha = 255,
      const FColor& Tint = FColor::White
  );
  void SubmitCube(
      const FTransform3D& Transform,
      const FColor& Color,
      bool Fill = true,
      ERenderLayer3D Layer = ERenderLayer3D::World
  );
  void SubmitSphere(
      const FVector3D& Center,
      float Radius,
      const FColor& Color,
      bool Fill = true,
      ERenderLayer3D Layer = ERenderLayer3D::World
  );
  void SubmitLine3D(
      const FVector3D& Start,
      const FVector3D& End,
      const FColor& Color,
      ERenderLayer3D Layer = ERenderLayer3D::World
  );
  void SubmitStaticMesh(
      const FTransform3D& Transform,
      int ModelHandle,
      const FColor& Tint = FColor::White,
      int MaterialHandle = 0
  );
  void SubmitDirectionalLight(const FDirectionalLightRenderData& Light);
  void SubmitSprite3D(
      const FTransform3D& Transform,
      int TextureHandle,
      const FVector2D& Size,
      const FVector2D& Pivot,
      float RotationDegrees,
      ESpriteBillboardMode BillboardMode,
      const FColor& Tint = FColor::White
  );
  void SubmitGrid3D(int Slices, float Spacing, EGridPlane Plane = EGridPlane::XZ);

  FVector2D WorldToScreen(const FVector2D& worldPosition) const;
  FVector2D ScreenToWorld(const FVector2D& screenPosition) const;
  void SetRenderTargetSize(int Width, int Height);
  const FVector2D& GetRenderTargetSize() const;
  FScreenRenderArea GetScreenRenderArea() const;
  FRect2D GetScreenRect() const;
  bool IsScreenPointVisible(const FVector2D& ScreenPosition) const;

  void Draw();
  /// @brief Editor専用のコマンドを除いて描画する。送信済みのコマンドは残るため、続けてDrawを呼べる。
  void DrawGameView();

  void SetCameraView(MCamera2DComponent* m);
  MCamera2DComponent* GetCamera();
  void SetCameraView3D(MCamera3DComponent* Camera);
  MCamera3DComponent* GetCamera3D();
  void SetViewCullingEnabled(bool BEnabled);
  bool IsViewCullingEnabled() const;
  void SetViewCullingMargin(float Margin);
  float GetViewCullingMargin() const;
  std::size_t GetLastSubmittedCommandCount() const;
  std::size_t GetLastCulledCommandCount() const;

 private:
  friend class FEditorRenderScope;

  void UpdateDrawStatistics();
  FRenderContext BuildRenderContext() const;
  bool IsCommandVisible(const RenderCommand& Command, const FRenderContext& Context) const;
  void CullCommands(const FRenderContext& Context);
  void SortCommands();
  void DrawCommands(const FRenderContext& Context);
  void DrawCommand(const RenderCommand& Command, const FRenderContext& Context);

  RenderSystemImpl* Impl = nullptr;
};

/// @brief 有効な間にRenderSystemへ送信された描画を、ゲーム画面に写さないEditor専用の描画として扱う。
class BROCCOLI_ENGINE_API FEditorRenderScope {
 public:
  explicit FEditorRenderScope(bool EditorOnly);
  ~FEditorRenderScope();

  FEditorRenderScope(const FEditorRenderScope&) = delete;
  FEditorRenderScope& operator=(const FEditorRenderScope&) = delete;

 private:
  bool Previous = false;
};
