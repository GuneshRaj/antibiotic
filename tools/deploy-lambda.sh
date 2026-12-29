#!/bin/sh
# Puts examples/orders on AWS Lambda with a public address, using the AWS CLI's own sign-in.
#
#   sh tools/deploy-lambda.sh            create it, or update its code
#   sh tools/deploy-lambda.sh remove     delete everything this script made
#
# AWS_REGION picks the region (default ap-southeast-1); AWS_PROFILE picks the sign-in.
set -eu
cd "$(dirname "$0")/.."
name=${ABX_FUNCTION:-antibiotic-orders}
role="$name-role"
zip=examples/orders/dist/lambda.zip
policy=arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
AWS_REGION=${AWS_REGION:-ap-southeast-1}
AWS_DEFAULT_REGION=$AWS_REGION   # what version 1 of the CLI reads
AWS_PAGER=
export AWS_REGION AWS_DEFAULT_REGION AWS_PAGER

command -v aws >/dev/null || { echo "the AWS CLI is not installed" >&2; exit 1; }
account=$(aws sts get-caller-identity --query Account --output text) || { echo "the AWS CLI is not signed in" >&2; exit 1; }
echo "AWS account $account, region $AWS_REGION, function $name"

# Everything made here carries this tag, so nothing else with the same name is ever touched.
ours() {
  [ "$(aws lambda list-tags --resource "arn:aws:lambda:$AWS_REGION:$account:function:$name" --query 'Tags.project' --output text 2>/dev/null)" = antibiotic ]
}
role_tag() { aws iam list-role-tags --role-name "$role" --query "Tags[?Key=='project'].Value | [0]" --output text 2>/dev/null; }
exists() { aws lambda get-function-configuration --function-name "$name" >/dev/null 2>&1; }

if exists && ! ours; then
  echo "a function called $name exists that this script did not make; set ABX_FUNCTION to another name" >&2
  exit 1
fi

if [ "${1:-}" = remove ]; then
  exists && aws lambda delete-function --function-name "$name" >/dev/null && echo "deleted the function"
  if [ "$(role_tag)" = antibiotic ]; then
    aws iam detach-role-policy --role-name "$role" --policy-arn "$policy" 2>/dev/null || true
    aws iam delete-role --role-name "$role" && echo "deleted the role"
  fi
  aws logs delete-log-group --log-group-name "/aws/lambda/$name" 2>/dev/null && echo "deleted the logs" || true
  exit 0
fi

[ -f "$zip" ] || { echo "$zip is missing: run abx build --target lambda in examples/orders" >&2; exit 1; }

if exists; then
  aws lambda update-function-code --function-name "$name" --zip-file "fileb://$zip" >/dev/null
  aws lambda wait function-updated-v2 --function-name "$name"
  echo "updated the code"
else
  aws iam get-role --role-name "$role" >/dev/null 2>&1 || {
    aws iam create-role --role-name "$role" --tags Key=project,Value=antibiotic --assume-role-policy-document \
      '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
    echo "made the role $role"
  }
  [ "$(role_tag)" = antibiotic ] || { echo "a role called $role exists that this script did not make; set ABX_FUNCTION to another name" >&2; exit 1; }
  aws iam attach-role-policy --role-name "$role" --policy-arn "$policy"
  # The session secret goes through a private file, so it never shows in a process list or here.
  env=$(mktemp); trap 'rm -f "$env"' EXIT
  printf '{"Variables":{"ABX_SECRET":"%s","ORDERS_DB":"/tmp/orders.db","SHOP_NAME":"Antibiotic on Lambda"}}' "$(openssl rand -hex 32)" > "$env"
  try=0
  # A new role takes a few seconds before Lambda may use it.
  until out=$(aws lambda create-function --function-name "$name" --runtime provided.al2023 --handler bootstrap \
      --architectures arm64 --memory-size 256 --timeout 15 --tags project=antibiotic \
      --role "arn:aws:iam::$account:role/$role" --environment "file://$env" --zip-file "fileb://$zip" \
      --query FunctionArn --output text 2>&1); do
    try=$((try + 1))
    case $out in *"cannot be assumed"*) ;; *) echo "$out" >&2; exit 1 ;; esac
    [ $try -lt 12 ] || { echo "$out" >&2; exit 1; }
    sleep 5
  done
  aws lambda wait function-active-v2 --function-name "$name"
  echo "made the function"
fi

aws lambda get-function-url-config --function-name "$name" >/dev/null 2>&1 ||
  aws lambda create-function-url-config --function-name "$name" --auth-type NONE >/dev/null
# A public address needs both permissions. Adding one that is there already is not a problem.
allow() {
  if ! out=$(aws lambda add-permission --function-name "$name" --principal '*' "$@" 2>&1); then
    case $out in *ResourceConflictException*) ;; *) echo "$out" >&2; exit 1 ;; esac
  fi
}
allow --statement-id public-url --action lambda:InvokeFunctionUrl --function-url-auth-type NONE
allow --statement-id public-invoke --action lambda:InvokeFunction --invoked-via-function-url

url=$(aws lambda get-function-url-config --function-name "$name" --query FunctionUrl --output text)
url=${url%/}
echo "address: $url/"
[ -z "${ABX_NO_CHECK:-}" ] || exit 0

bad=0
see() { # label, wanted status, curl arguments
  label=$1; want=$2; shift 2
  got=$(curl -s -o /dev/null -w '%{http_code} in %{time_total}s' "$@") || true
  case $got in "$want "*) echo "ok    $label: $got" ;; *) echo "FAIL  $label: wanted $want, got $got"; bad=1 ;; esac
}
sleep 3
see "first page (cold start)" 200 "$url/"
see "second page (warm)" 200 "$url/"
see "style sheet" 200 "$url/style.css"
see "unknown page" 404 "$url/nope"
see "new order without signing in" 303 "$url/new"
see "JSON" 200 "$url/api/orders"
jar=$(mktemp)
see "signing in" 303 -c "$jar" -H "Origin: $url" -d name=Test "$url/login"
see "saving an order" 303 -b "$jar" -H "Origin: $url" -d 'customer=First&total=180' "$url/new"
see "a form from another site" 403 -b "$jar" -H "Origin: https://evil.example" -d 'customer=x&total=1' "$url/new"
rm -f "$jar"
echo
aws logs filter-log-events --log-group-name "/aws/lambda/$name" --filter-pattern '"Init Duration"' --query 'events[-1].message' --output text 2>/dev/null || true
echo "remove it with: sh tools/deploy-lambda.sh remove"
exit $bad
