# Ingestion Lambda as a container image (same pattern as Module 6).
FROM public.ecr.aws/lambda/python:3.12
COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt
COPY handler.py datasets.json ${LAMBDA_TASK_ROOT}/
CMD ["handler.lambda_handler"]
