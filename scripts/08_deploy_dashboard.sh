#!/usr/bin/env bash
# 08 - Run the Streamlit dashboard as one ECS Fargate task with a public IP. Prints the URL.
#      Stop it with:  bash 08_deploy_dashboard.sh stop      (cleanup.sh also stops it)
set -euo pipefail
source "$(dirname "$0")/config.sh"
IMAGE="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${DASH_REPO}:latest"
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SUBNET=$(aws ec2 describe-subnets --filters Name=vpc-id,Values="$VPC" Name=default-for-az,Values=true --query 'Subnets[0].SubnetId' --output text)

if [ "${1:-}" = "stop" ]; then
  for t in $(aws ecs list-tasks --cluster "$DASH_CLUSTER" --query 'taskArns[]' --output text 2>/dev/null); do
    aws ecs stop-task --cluster "$DASH_CLUSTER" --task "$t" >/dev/null && echo "stopped $t"; done
  exit 0
fi

aws ecs describe-clusters --clusters "$DASH_CLUSTER" --query 'clusters[?status==`ACTIVE`]' --output text | grep -q . || \
  aws ecs create-cluster --cluster-name "$DASH_CLUSTER" >/dev/null
aws logs create-log-group --log-group-name "$DASH_LOG_GROUP" 2>/dev/null || true

# roles: execution role pulls the image and writes logs; task role lets the app query Athena on the gold tables only
TRUST='{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
aws iam get-role --role-name "$DASH_EXEC_ROLE" >/dev/null 2>&1 || { aws iam create-role --role-name "$DASH_EXEC_ROLE" --assume-role-policy-document "$TRUST" >/dev/null;
  aws iam attach-role-policy --role-name "$DASH_EXEC_ROLE" --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy; sleep 10; }
aws iam get-role --role-name "$DASH_TASK_ROLE" >/dev/null 2>&1 || aws iam create-role --role-name "$DASH_TASK_ROLE" --assume-role-policy-document "$TRUST" >/dev/null
aws iam put-role-policy --role-name "$DASH_TASK_ROLE" --policy-name "${TAG}-dashboard-athena" --policy-document "{
 \"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":[\"athena:StartQueryExecution\",\"athena:GetQueryExecution\",\"athena:GetQueryResults\"],\"Resource\":\"arn:aws:athena:${AWS_REGION}:${ACCOUNT_ID}:workgroup/${ATHENA_WG}\"},
  {\"Effect\":\"Allow\",\"Action\":[\"glue:GetDatabase\",\"glue:GetTable\",\"glue:GetTables\",\"glue:GetPartitions\"],\"Resource\":[\"arn:aws:glue:${AWS_REGION}:${ACCOUNT_ID}:catalog\",\"arn:aws:glue:${AWS_REGION}:${ACCOUNT_ID}:database/${DB_GOLD}\",\"arn:aws:glue:${AWS_REGION}:${ACCOUNT_ID}:table/${DB_GOLD}/*\"]},
  {\"Effect\":\"Allow\",\"Action\":[\"s3:GetObject\"],\"Resource\":[\"arn:aws:s3:::${BUCKET}/gold/*\",\"arn:aws:s3:::${BUCKET}/athena-results/*\"]},
  {\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\"],\"Resource\":\"arn:aws:s3:::${BUCKET}/athena-results/*\"},
  {\"Effect\":\"Allow\",\"Action\":[\"s3:ListBucket\",\"s3:GetBucketLocation\"],\"Resource\":\"arn:aws:s3:::${BUCKET}\"}]}"

# security group: port 8501 only. Default is open to the internet because the data is public CMS data;
# set DASH_ALLOWED_CIDR=<your.ip>/32 to restrict it.
SG=$(aws ec2 describe-security-groups --filters Name=group-name,Values="$DASH_SG" Name=vpc-id,Values="$VPC" --query 'SecurityGroups[0].GroupId' --output text)
if [ "$SG" = "None" ]; then
  SG=$(aws ec2 create-security-group --group-name "$DASH_SG" --description "Streamlit dashboard 8501" --vpc-id "$VPC" --query GroupId --output text)
  aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 8501 --cidr "${DASH_ALLOWED_CIDR:-0.0.0.0/0}" >/dev/null
fi

aws ecs register-task-definition --family "$DASH_TASK" --requires-compatibilities FARGATE --network-mode awsvpc \
  --cpu 512 --memory 1024 --runtime-platform cpuArchitecture=X86_64,operatingSystemFamily=LINUX \
  --execution-role-arn "arn:aws:iam::${ACCOUNT_ID}:role/${DASH_EXEC_ROLE}" --task-role-arn "arn:aws:iam::${ACCOUNT_ID}:role/${DASH_TASK_ROLE}" \
  --container-definitions "[{\"name\":\"dashboard\",\"image\":\"${IMAGE}\",\"essential\":true,
     \"portMappings\":[{\"containerPort\":8501,\"protocol\":\"tcp\"}],
     \"environment\":[{\"name\":\"DATA_SOURCE\",\"value\":\"athena\"},{\"name\":\"ATHENA_DB\",\"value\":\"${DB_GOLD}\"},
                      {\"name\":\"ATHENA_WORKGROUP\",\"value\":\"${ATHENA_WG}\"},{\"name\":\"AWS_DEFAULT_REGION\",\"value\":\"${AWS_REGION}\"}],
     \"logConfiguration\":{\"logDriver\":\"awslogs\",\"options\":{\"awslogs-group\":\"${DASH_LOG_GROUP}\",\"awslogs-region\":\"${AWS_REGION}\",\"awslogs-stream-prefix\":\"dash\"}}}]" >/dev/null

for i in 1 2 3 4 5 6; do   # a brand-new task role can take ~30 s before ECS may assume it
  TASK=$(aws ecs run-task --cluster "$DASH_CLUSTER" --launch-type FARGATE --task-definition "$DASH_TASK" \
    --network-configuration "awsvpcConfiguration={subnets=[$SUBNET],securityGroups=[$SG],assignPublicIp=ENABLED}" \
    --query 'tasks[0].taskArn' --output text) && break
  echo "task role not ready yet, retrying in 10 s"; sleep 10
done
echo "waiting for task to start..."; aws ecs wait tasks-running --cluster "$DASH_CLUSTER" --tasks "$TASK"
ENI=$(aws ecs describe-tasks --cluster "$DASH_CLUSTER" --tasks "$TASK" --query "tasks[0].attachments[0].details[?name=='networkInterfaceId'].value" --output text)
IP=$(aws ec2 describe-network-interfaces --network-interface-ids "$ENI" --query 'NetworkInterfaces[0].Association.PublicIp' --output text)
echo "Dashboard: http://${IP}:8501"
