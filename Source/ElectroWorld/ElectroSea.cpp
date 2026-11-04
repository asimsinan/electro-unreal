#include "ElectroSea.h"

#include "Camera/PlayerCameraManager.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "ProceduralMeshComponent.h"

AElectroSea::AElectroSea()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;  // after the camera has moved this frame
	Mesh = CreateDefaultSubobject<UProceduralMeshComponent>(TEXT("Mesh"));
	RootComponent = Mesh;
	Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Mesh->SetCastShadow(false);
	Mesh->bAffectDistanceFieldLighting = false;
	Mesh->SetMobility(EComponentMobility::Movable);
}

void AElectroSea::BeginPlay()
{
	Super::BeginPlay();
	Build();
}

void AElectroSea::Build()
{
	// ring k: cells of Cell * 2^k over +-64 cells, less the inner +-32 (ring k-1); ring 0 whole
	TArray<FVector> V;
	TArray<int32> T;
	TArray<FVector> N;
	TArray<FProcMeshTangent> Tg;
	const int32 Half = 64;
	for (int32 k = 0; k < Levels; ++k)
	{
		const float S = Cell * float(1 << k);
		const int32 Base = V.Num();
		const int32 W = 2 * Half + 1;
		for (int32 j = 0; j < W; ++j)
		{
			for (int32 i = 0; i < W; ++i)
			{
				V.Add(FVector((i - Half) * S, (j - Half) * S, 0.f));
				N.Add(FVector::UpVector);
				Tg.Add(FProcMeshTangent(1.f, 0.f, 0.f));
			}
		}
		for (int32 j = 0; j < 2 * Half; ++j)
		{
			for (int32 i = 0; i < 2 * Half; ++i)
			{
				const bool bInner = k > 0 && i >= Half / 2 && i < Half * 3 / 2 && j >= Half / 2 && j < Half * 3 / 2;
				if (bInner)
				{
					continue;
				}
				const int32 a = Base + j * W + i, b = a + 1, c = a + W, d = c + 1;
				// counter-clockwise seen from above in Unreal's left-handed frame: (a, c, b), (b, c, d)
				T.Append({a, c, b, b, c, d});
			}
		}
		Step = S;
	}
	Mesh->CreateMeshSection(0, V, T, N, {}, {}, Tg, false);
	if (Material)
	{
		Mesh->SetMaterial(0, Material);
	}
	// the waves lift the vertices by up to about a metre: bounds wide enough never to cull it
	Mesh->SetBoundsScale(1.5f);
	Step *= 2.f;  // whole steps of the coarsest ring's two cells: every ring's lattice lands on itself
	UE_LOG(LogTemp, Display, TEXT("ElectroSea: %d vertices, %d triangles, out to %.0f m"), V.Num(), T.Num() / 3, Half * Step / 2.f / 100.f);
}

void AElectroSea::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (!PC || !PC->PlayerCameraManager)
	{
		return;
	}
	const FVector C = PC->PlayerCameraManager->GetCameraLocation();
	SetActorLocation(FVector(FMath::RoundToDouble(C.X / Step) * Step, FMath::RoundToDouble(C.Y / Step) * Step, SeaZ));
}
