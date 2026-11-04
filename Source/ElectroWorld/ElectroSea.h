#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ElectroSea.generated.h"

class UProceduralMeshComponent;
class UMaterialInterface;

// U53.2: the sea near the camera as real wave geometry. A square grid round the camera in nested rings, each twice as
// coarse as the one inside it (Levels rings of 128 x 128 cells from Cell cm: 0.5 m to 8 m cells, out to 512 m;
// 83,205 vertices, 131,072 triangles), moved
// with the camera in whole steps of the coarsest cell (so no vertex slides over the waves). The material (make_sea.py)
// lifts and shifts its vertices by the same Gerstner waves whose slopes give every pixel its normal; past the grid the
// level's flat Water plane, a little lower, carries the same normals and fills any crack between two rings.
UCLASS()
class ELECTROWORLD_API AElectroSea : public AActor
{
	GENERATED_BODY()

public:
	AElectroSea();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UMaterialInterface> Material;
	UPROPERTY(EditAnywhere, Category = "Electro") float Cell = 50.f;  // cm, the finest ring's cell
	UPROPERTY(EditAnywhere, Category = "Electro") int32 Levels = 5;
	UPROPERTY(EditAnywhere, Category = "Electro") float SeaZ = 8.f;  // cm, the mean sea surface (the Water plane's height before U53)

private:
	void Build();

	UPROPERTY() TObjectPtr<UProceduralMeshComponent> Mesh;
	float Step = 800.f;
};
