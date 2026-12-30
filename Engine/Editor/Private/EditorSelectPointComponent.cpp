#include "EditorSelectPointComponent.h"

#include "Actor.h"
#include "RenderSystem.h"
#include "Sprite2DComponent.h"

namespace {
class MEditorOnlySpriteComponent final : public MSprite2DComponent {
 public:
  DEFINE_ACTOR_COMPONENT_CLASS(MEditorOnlySpriteComponent)
  void Draw() override {
    const FEditorRenderScope Scope(true);
    MSprite2DComponent::Draw();
  }
};

#ifdef _EDITOR
void AttachSelectPoint(AActor* Actor) {
  auto* SelectPoint = NewObject<EditorSelectPointComponent>(Actor);
  if (SelectPoint) SelectPoint->RegisterComponent();
}

const bool SelectPointCallbackRegistered =
    (AActor::SetWorldAssignedCallback(&AttachSelectPoint), true);
#endif
}  // namespace

EditorSelectPointComponent::EditorSelectPointComponent() {}

void EditorSelectPointComponent::Draw() { SelectPointSprite->SetWorldScale2D(FScale(1.0f)); }

void EditorSelectPointComponent::Selected(bool bSelected) {
  FColor color = bSelected ? FColor{255, 255, 0} : FColor{255, 0, 0};
  SelectPointSprite->SubmitCircle(10, color, 1);
}

void EditorSelectPointComponent::OnRegister() {
  SelectPointSprite = NewObject<MEditorOnlySpriteComponent>(GetOwner());
  if (SelectPointSprite == nullptr) {
    return;
  }
  SelectPointSprite->SetRenderSettings(100, RenderSpace::World);
  SelectPointSprite->AttachToComponent(this);
  SelectPointSprite->SubmitCircle(8.0f, FColor{255, 0, 0}, true);
  SelectPointSprite->RegisterComponent();
}
