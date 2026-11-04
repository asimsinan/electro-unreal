#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ElectroInstances.generated.h"

// One kind of prop (a tree, a lamp, a water tank) and where it stands.
USTRUCT(BlueprintType)
struct FElectroInstanceSet
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere) TObjectPtr<UStaticMesh> Mesh;
	UPROPERTY(EditAnywhere) TArray<FTransform> Transforms;
	UPROPERTY(EditAnywhere) bool bSolid = true;  // false: a sheet on a wall or the road (graffiti, a manhole cover): no shadow, no collision
	UPROPERTY(EditAnywhere) TArray<float> Custom;  // U54.4: one value per transform for the material (PerInstanceCustomData 0: a shop sign's name in the atlas)
	UPROPERTY(EditAnywhere) TObjectPtr<UMaterialInterface> Paint;  // U53.7: on the slot PaintSlot instead of the model's own (a parked car's colour)
	UPROPERTY(EditAnywhere) FName PaintSlot;
	UPROPERTY(EditAnywhere) TMap<FName, TObjectPtr<UMaterialInterface>> Overrides;
	UPROPERTY(EditAnywhere) float CullDistance = 0.f;  // cm, > 0: this set's own, nearer than the actor's (the parked cars)  // and others by slot (the cars' glass made opaque)
	UPROPERTY(EditAnywhere) float GroundUp = -1.f;  // >= 0: in play, each stood this many cm over the ground traced 1.5 m in front of it (a wall's graffiti over its pavement)
};

// The city's props, drawn instanced (one hierarchical instanced component per kind): the import script
// (Tools/import_city.py) fills Sets from the exported index; the components are rebuilt on construction.
UCLASS()
class ELECTROWORLD_API AElectroInstances : public AActor
{
	GENERATED_BODY()

public:
	AElectroInstances();
	virtual void OnConstruction(const FTransform& Transform) override;
	virtual void BeginPlay() override;

private:
	void Build(bool bTraceGround = false);

public:

	UPROPERTY(EditAnywhere, Category = "Electro") TArray<FElectroInstanceSet> Sets;
	UPROPERTY(EditAnywhere, Category = "Electro") float CullDistance = 150000.f;  // cm: props further away are not drawn (1.5 km: the bird's-eye view)
};
