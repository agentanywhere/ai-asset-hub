# ai-asset-hub-aws (Terraform module)

Provisions **Amazon RDS for PostgreSQL 16**, a **versioned private S3 bucket** for artifacts, and an **IAM policy** to attach to the API task role (IRSA on EKS, `task_role` on ECS, or an EC2 instance profile).

HTTP **ingress** (ALB, CloudFront, API Gateway) is intentionally out of scope: front it with your platform’s ingress controller, `aws_lb` module, or existing edge.

## Usage

```hcl
module "aihub" {
  source = "../path/to/ai-asset-hub/deploy/terraform/modules/ai-asset-hub-aws"

  name_prefix = "prod-aihub"
  vpc_id      = var.vpc_id
  private_subnet_ids = var.private_db_subnet_ids

  allowed_security_group_ids = [var.eks_node_security_group_id]

  db_password = var.db_password
  tags = {
    Project = "ai-asset-hub"
  }
}
```

## Wiring the application

- **Database:** build `DATABASE_URL` as `postgresql+asyncpg://<user>:<password>@<rds_address>:5432/<db_name>` (see outputs). Use AWS Secrets Manager or SSM for the password; do not hardcode in Terraform outputs.
- **Object storage:** the API today uses S3 settings with historical **`MINIO_*`** names. For native S3, set endpoint to the regional S3 API, enable path-style or virtual-host style as required, and use IAM credentials from the role that has `api_s3_policy_arn` attached. Validate against a staging bucket first.
- **Helm / EKS:** set `postgresql.enabled: false` and `secrets.databaseUrl` from the RDS output, and for the bucket set `minio.enabled: false` with `s3.endpoint`, `s3.bucket` and `s3.existingSecret` (keys `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`); see the chart README.

## Inputs (summary)

| Name | Description |
|------|-------------|
| `name_prefix` | Resource prefix (S3 bucket name includes this; must be globally unique). |
| `vpc_id` / `private_subnet_ids` | RDS network placement. |
| `allowed_security_group_ids` / `allowed_cidr_blocks` | **At least one** should allow Postgres 5432 from your compute. |
| `db_password` | Master user password (sensitive). |

## Outputs

- `rds_address`, `rds_port`, `rds_database_name`, `rds_username`
- `artifact_bucket_id`, `artifact_bucket_arn`
- `api_s3_policy_arn`: attach to the API runtime role
- `database_url_asyncpg_template`: example URL with `<PASSWORD>` placeholder

## `terraform fmt` / `validate`

```bash
cd deploy/terraform/modules/ai-asset-hub-aws
terraform init -backend=false
terraform validate
```
