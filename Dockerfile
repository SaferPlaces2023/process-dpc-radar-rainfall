# Copyright (c) 2025 Gecosistema S.r.l.

#FROM ghcr.io/osgeo/gdal:ubuntu-small-3.7.0
FROM 901702069075.dkr.ecr.us-east-1.amazonaws.com/docker-gdal

COPY src /var/tmp/process_dpc_radar_retriever/src
COPY pyproject.toml /var/tmp/process_dpc_radar_retriever/
COPY README.md /var/tmp/process_dpc_radar_retriever/
WORKDIR /var/tmp/process_dpc_radar_retriever
RUN pip install .

# Fix PROJ version conflict: base image has PROJ v4 database, rasterio/pyproj expect v6+.
# Install system PROJ from apt, force rasterio and pyproj to rebuild against it,
# then override PROJ_DATA so both libraries find the updated database at runtime.
RUN apt-get update && \
    apt-get install -y --no-install-recommends proj-bin libproj-dev proj-data && \
    pip install --upgrade --force-reinstall pyproj rasterio && \
    apt-get clean && rm -rf /var/lib/apt/lists/*
ENV PROJ_DATA=/usr/share/proj

#Clean up
RUN pip cache purge
RUN apt-get remove -y git && \
    apt-get autoremove -y && \
    apt-get clean
RUN rm -rf /var/tmp/process_dpc_radar_retriever/

# AWS Lambda
# copy the entrypoint script to use it like awslinux2
RUN pip install awslambdaric
COPY lambda-entrypoint.sh /lambda-entrypoint.sh
RUN chmod +x /lambda-entrypoint.sh

COPY ./lambda/* /var/task/
WORKDIR /var/task

# Dual-mode processor configuration
# DPC_PROCESSOR_MODE: "local" (default) or "lambda"
# - "local": Run retriever logic locally in the processor (backward compatible)
# - "lambda": Invoke Lambda function for processing (requires DPC_RETRIEVER_LAMBDA_FUNCTION_NAME)
ENV DPC_PROCESSOR_MODE=lambda
ENV AWS_REGION=us-east-1
# DPC_RETRIEVER_LAMBDA_FUNCTION_NAME should be set at runtime or via AWS Lambda config

# These following lines are for the AWS Lambda and should be set on the AWS Lambda function on aws web console
# or using aws lambda update-function-configuration --function-name <function-name> --handler <handler-name>
# ENTRYPOINT [ "/opt/venv/bin/python", "-m", "awslambdaric" ] for Ubuntu
# ENTRYPOINT [ "/lambda-entrypoint.sh" ] for awslinux2 and Ubuntu
# CMD [ "lambda_function.lambda_handler" ]
CMD ["bash"]
