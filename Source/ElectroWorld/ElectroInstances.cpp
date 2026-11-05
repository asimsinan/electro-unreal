#include "ElectroInstances.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "ElectroStreet.h"
#include "Engine/World.h"
#include "EngineUtils.h"

AElectroInstances::AElectroInstances()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AElectroInstances::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	Build();
}

void AElectroInstances::BeginPlay()  // the components made in the editor are not saved with the level: made again here
{
	Super::BeginPlay();
	Build(true);
}

void AElectroInstances::Build(bool bTraceGround)
{
	TArray<UHierarchicalInstancedStaticMeshComponent*> Old;
	GetComponents(Old);
	for (UHierarchicalInstancedStaticMeshComponent* C : Old)
	{
		C->DestroyComponent();
	}
	for (const FElectroInstanceSet& S : Sets)
	{
		if (!S.Mesh || S.Transforms.Num() == 0 || (S.Paint && FParse::Param(FCommandLine::Get(), TEXT("NoParked"))))  // -NoParked: for timing
		{
			continue;
		}
		UHierarchicalInstancedStaticMeshComponent* C = NewObject<UHierarchicalInstancedStaticMeshComponent>(this);
		C->SetStaticMesh(S.Mesh);
		for (const TPair<FName, TObjectPtr<UMaterialInterface>>& O : S.Overrides)
		{
			C->SetMaterialByName(O.Key, O.Value);
		}
		if (S.Paint)  // a parked car: out of Lumen's distance fields, as the moving ones (65,000 of them)
		{
			C->SetMaterialByName(S.PaintSlot, S.Paint);
			C->bAffectDistanceFieldLighting = false;
			C->InstancingRandomSeed = 7919 + int32(GetTypeHash(S.Mesh->GetFName()) % 1000) + S.Transforms.Num();  // PerInstanceRandom: each car its own plate (U53.8), fixed
		}
		C->SetupAttachment(RootComponent);
		C->SetCullDistances(0, S.CullDistance > 0.f ? FMath::Min(S.CullDistance, CullDistance) : CullDistance);
		C->SetMobility(EComponentMobility::Static);
		C->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);  // trees, lamps, clutter: the third-person camera's arm passes them
		if (!S.bSolid)
		{
			C->SetCastShadow(false);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		}
		const bool bCustom = S.Custom.Num() == S.Transforms.Num();
		if (bCustom)
		{
			C->NumCustomDataFloats = 1;
		}
		C->RegisterComponent();
		if (bCustom)  // the values follow the instances (the tree reorders them: its own indices)
		{
			const TArray<int32> Ids = C->AddInstances(S.Transforms, true, true);
			for (int32 i = 0; i < Ids.Num(); ++i)
			{
				C->SetCustomDataValue(Ids[i], 0, S.Custom[i], false);
			}
			C->MarkRenderStateDirty();
			continue;
		}
		if (bTraceGround && S.GroundUp >= 0.f && GetWorld())
		{
			// the ground in front of each, on the city's triangles (not the props or the cars): from 2.5 m over its
			// placed height (under the balconies) to 4 m under
			FCollisionQueryParams Q(TEXT("ElectroInstancesGround"), true, this);
			for (TActorIterator<AElectroInstances> It(GetWorld()); It; ++It)
			{
				Q.AddIgnoredActor(*It);
			}
			for (TActorIterator<AElectroTraffic> It(GetWorld()); It; ++It)
			{
				Q.AddIgnoredActor(*It);
			}
			TArray<FTransform> Xf = S.Transforms;
			for (FTransform& T : Xf)
			{
				const FVector Out = T.GetLocation() + T.GetRotation().GetForwardVector() * 150.f;
				FHitResult Hit;
				if (GetWorld()->LineTraceSingleByChannel(Hit, Out + FVector(0, 0, 250.f), Out - FVector(0, 0, 400.f), ECC_Visibility, Q))
				{
					T.SetLocation(FVector(T.GetLocation().X, T.GetLocation().Y, Hit.ImpactPoint.Z + S.GroundUp));
				}
			}
			C->AddInstances(Xf, false, true);
			continue;
		}
		C->AddInstances(S.Transforms, false, true);
	}
}
