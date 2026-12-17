#!/usr/bin/env bash
# Jednorazowe przygotowanie Azure dla aplikacji perfumeria-system.
# Uruchamiane w Azure Cloud Shell (Bash). Pyta o region, nazwę serwera bazy i hasło do bazy.
# Hasło nie jest nigdzie wypisywane ani zapisywane w repozytorium: trafia tylko do sekretów aplikacji w Azure.
set -euo pipefail

GRUPA=perfumeria-rg
SRODOWISKO=perfumeria-env
APLIKACJA=perfumeria-app
TOZSAMOSC=perfumeria-github
REPO=alicjahynowska/perfumeria-system

read -rp "Region (ten sam co baza, np. spaincentral): " REGION
read -rp "Nazwa serwera bazy (np. perfumeria-db-alicja.postgres.database.azure.com): " SERWER
read -rp "Login administratora bazy [perfumeria_admin]: " LOGIN
LOGIN=${LOGIN:-perfumeria_admin}
read -rsp "Hasło do bazy (nie będzie widoczne): " HASLO; echo

HASLO_URL=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$HASLO")
DATABASE_URL="postgres://${LOGIN}:${HASLO_URL}@${SERWER}:5432/perfumeria?sslmode=require"
SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')

echo "1/6 Włączanie usług Container Apps w subskrypcji (może potrwać kilka minut)..."
az extension add --name containerapp --upgrade --only-show-errors
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait

echo "2/6 Tworzenie środowiska Container Apps..."
az containerapp env create --name "$SRODOWISKO" --resource-group "$GRUPA" --location "$REGION" --only-show-errors -o none

echo "3/6 Tworzenie aplikacji..."
az containerapp create \
  --name "$APLIKACJA" --resource-group "$GRUPA" --environment "$SRODOWISKO" \
  --image "ghcr.io/${REPO}:latest" \
  --target-port 8000 --ingress external \
  --cpu 0.5 --memory 1.0Gi --min-replicas 0 --max-replicas 1 \
  --secrets "database-url=${DATABASE_URL}" "django-secret-key=${SECRET_KEY}" \
  --env-vars DATABASE_URL=secretref:database-url DJANGO_SECRET_KEY=secretref:django-secret-key \
             DJANGO_ALLOWED_HOSTS=.azurecontainerapps.io "DJANGO_CSRF_TRUSTED_ORIGINS=https://*.azurecontainerapps.io" \
  --only-show-errors -o none

echo "4/6 Tworzenie tożsamości dla GitHub Actions..."
az identity create --name "$TOZSAMOSC" --resource-group "$GRUPA" --location "$REGION" -o none
CLIENT_ID=$(az identity show --name "$TOZSAMOSC" --resource-group "$GRUPA" --query clientId -o tsv)
PRINCIPAL_ID=$(az identity show --name "$TOZSAMOSC" --resource-group "$GRUPA" --query principalId -o tsv)

echo "5/6 Nadawanie uprawnień do grupy zasobów..."
ZAKRES=$(az group show --name "$GRUPA" --query id -o tsv)
for i in 1 2 3 4 5 6; do
  az role assignment create --assignee-object-id "$PRINCIPAL_ID" --assignee-principal-type ServicePrincipal \
    --role Contributor --scope "$ZAKRES" -o none && break
  echo "   tożsamość jeszcze się tworzy, ponawiam za 20 s..."; sleep 20
done

echo "6/6 Zaufanie dla GitHub Actions (bez haseł, przez OpenID Connect)..."
# GitHub przedstawia się identyfikatorem z numerami konta i repozytorium,
# np. repo:alicjahynowska@191497939/perfumeria-system@1492498726:environment:produkcja
OWNER_ID=$(curl -fsS "https://api.github.com/users/${REPO%%/*}" | python3 -c 'import sys, json; print(json.load(sys.stdin)["id"])')
REPO_ID=$(curl -fsS "https://api.github.com/repos/${REPO}" | python3 -c 'import sys, json; print(json.load(sys.stdin)["id"])')
az identity federated-credential create --name github-produkcja-id --identity-name "$TOZSAMOSC" --resource-group "$GRUPA" \
  --issuer https://token.actions.githubusercontent.com \
  --subject "repo:${REPO%%/*}@${OWNER_ID}/${REPO##*/}@${REPO_ID}:environment:produkcja" \
  --audiences api://AzureADTokenExchange -o none

ADRES=$(az containerapp show --name "$APLIKACJA" --resource-group "$GRUPA" --query properties.configuration.ingress.fqdn -o tsv)
echo
echo "Gotowe. Skopiuj poniższe 4 linie i wyślij je Claude (to nie są hasła):"
echo "AZURE_CLIENT_ID=${CLIENT_ID}"
echo "AZURE_TENANT_ID=$(az account show --query tenantId -o tsv)"
echo "AZURE_SUBSCRIPTION_ID=$(az account show --query id -o tsv)"
echo "ADRES=https://${ADRES}"
