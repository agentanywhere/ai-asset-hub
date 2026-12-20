{{- define "ai-asset-hub.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end }}

{{- define "ai-asset-hub.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- $name := default .Chart.Name .Values.nameOverride -}}
{{- if contains $name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}
{{- end }}

{{- define "ai-asset-hub.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | quote }}
app.kubernetes.io/name: {{ include "ai-asset-hub.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "ai-asset-hub.postgresHost" -}}
{{- printf "%s-postgresql" (include "ai-asset-hub.fullname" .) -}}
{{- end }}

{{- define "ai-asset-hub.redisHost" -}}
{{- printf "%s-redis" (include "ai-asset-hub.fullname" .) -}}
{{- end }}

{{/* Service name of the bundled object store (SeaweedFS S3 gateway). */}}
{{- define "ai-asset-hub.objectStoreHost" -}}
{{- printf "%s-seaweedfs" (include "ai-asset-hub.fullname" .) -}}
{{- end }}

{{/*
Fail fast when postgresql.auth.username would break Postgres 16+ initdb
(CREATE EXTENSION plpgsql: "invalid character in extension owner").
Forbidden in identifier: " $ ' \ and newlines.
*/}}
{{- define "ai-asset-hub.validatePostgresAuth" -}}
{{- if .Values.postgresql.enabled }}
{{- $u := .Values.postgresql.auth.username | default "" | toString }}
{{- if regexMatch ".*([\"$'\\\\]|[\r\n]).*" $u }}
{{- fail "postgresql.auth.username must not contain double-quote, dollar, single-quote, backslash, or newline (POSTGRES_USER / extension owner rules)" }}
{{- end }}
{{- end }}
{{- end }}

{{/* Signing key supplied (existing Secret or inline values)? */}}
{{- define "ai-asset-hub.signingKeyConfigured" -}}
{{- if or .Values.signing.existingSecret (and .Values.signing.privateKeyB64url .Values.signing.publicKeyB64url) -}}true{{- end -}}
{{- end }}

{{/* Secret that holds HUB_SIGNING_* (empty when the API generates its own key). */}}
{{- define "ai-asset-hub.signingSecretName" -}}
{{- if .Values.signing.existingSecret -}}
{{- .Values.signing.existingSecret -}}
{{- else if and .Values.signing.privateKeyB64url .Values.signing.publicKeyB64url -}}
{{- printf "%s-signing" (include "ai-asset-hub.fullname" .) -}}
{{- end -}}
{{- end }}

{{/* Secret that holds MINIO_ACCESS_KEY / MINIO_SECRET_KEY for an external S3 store. */}}
{{- define "ai-asset-hub.s3SecretName" -}}
{{- if .Values.s3.existingSecret -}}
{{- .Values.s3.existingSecret -}}
{{- else -}}
{{- printf "%s-app" (include "ai-asset-hub.fullname" .) -}}
{{- end -}}
{{- end }}

{{- define "ai-asset-hub.corsOrigins" -}}
{{- .Values.api.env.corsOrigins | default .Values.secrets.frontendBaseUrl -}}
{{- end }}

{{/*
Render-time checks for values the API's startup guard would refuse, so a bad
install fails at `helm install` with a message instead of a crash-looping pod.
*/}}
{{- define "ai-asset-hub.validate" -}}
{{- include "ai-asset-hub.validatePostgresAuth" . -}}
{{- $cors := include "ai-asset-hub.corsOrigins" . -}}
{{- if not $cors -}}
{{- fail "Set api.env.corsOrigins or secrets.frontendBaseUrl (the UI origin); the API needs explicit CORS origins" -}}
{{- end -}}
{{- if contains "*" $cors -}}
{{- fail "api.env.corsOrigins must list explicit origins: the API refuses a wildcard (*) when credentials are enabled" -}}
{{- end -}}
{{- if .Values.minio.enabled -}}
{{- $u := required "Set minio.rootUser (any name except minioadmin); see values.example.yaml" .Values.minio.rootUser -}}
{{- $p := required "Set minio.rootPassword (at least 8 characters); see values.example.yaml" .Values.minio.rootPassword -}}
{{- if eq $u "minioadmin" -}}
{{- fail "minio.rootUser must not be minioadmin: the API refuses that shipped default at startup" -}}
{{- end -}}
{{- if or (eq $p "minioadmin") (lt (len $p) 8) -}}
{{- fail "minio.rootPassword must be at least 8 characters and not minioadmin" -}}
{{- end -}}
{{- else if not .Values.filesystemStorage.enabled -}}
{{- $_ := required "Set s3.endpoint (or enable the bundled object store with minio.enabled, or filesystemStorage.enabled)" .Values.s3.endpoint -}}
{{- if not .Values.s3.existingSecret -}}
{{- $_ := required "Set s3.accessKey and s3.secretKey, or s3.existingSecret" .Values.s3.accessKey -}}
{{- $_ := required "Set s3.secretKey, or s3.existingSecret" .Values.s3.secretKey -}}
{{- end -}}
{{- end -}}
{{- if .Values.postgresql.enabled -}}
{{- $_ := required "Set postgresql.auth.password; see values.example.yaml" .Values.postgresql.auth.password -}}
{{- end -}}
{{- if and (not .Values.redis.enabled) (not .Values.redis.url) -}}
{{- fail "Set redis.url when redis.enabled is false: the API keeps its token revocation list in Redis" -}}
{{- end -}}
{{- if or .Values.signing.privateKeyB64url .Values.signing.publicKeyB64url -}}
{{- if not (and .Values.signing.privateKeyB64url .Values.signing.publicKeyB64url) -}}
{{- fail "Set both signing.privateKeyB64url and signing.publicKeyB64url, or use signing.existingSecret" -}}
{{- end -}}
{{- end -}}
{{- if .Values.filesystemStorage.enabled -}}
{{- if gt (int .Values.api.replicaCount) 1 -}}
{{- fail "filesystemStorage.enabled supports exactly one API replica: content lives on one ReadWriteOnce volume and the backend has no cross-host locking. Set api.replicaCount=1, or use an object store (minio.enabled or s3.*) to scale out" -}}
{{- end -}}
{{- if not (hasPrefix "/" .Values.filesystemStorage.mountPath) -}}
{{- fail "filesystemStorage.mountPath must be an absolute path" -}}
{{- end -}}
{{- if eq .Values.filesystemStorage.mountPath "/" -}}
{{- fail "filesystemStorage.mountPath must not be /" -}}
{{- end -}}
{{- end -}}
{{- if not (include "ai-asset-hub.signingKeyConfigured" .) -}}
{{- if gt (int .Values.api.replicaCount) 1 -}}
{{- fail "api.replicaCount > 1 needs a shared signing key: set signing.existingSecret (or signing.privateKeyB64url and signing.publicKeyB64url); otherwise each pod signs receipts with a different key" -}}
{{- end -}}
{{- if not .Values.signing.persistence.enabled -}}
{{- fail "No signing key is configured and signing.persistence.enabled is false: the API would generate a new key on every restart and earlier receipts would stop verifying. Set signing.existingSecret, or keep signing.persistence.enabled" -}}
{{- end -}}
{{- end -}}
{{- end }}
