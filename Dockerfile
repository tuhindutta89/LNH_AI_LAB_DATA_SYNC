# Use Python 3.10 on Debian Bullseye 
# (Debian is the most stable choice for Microsoft ODBC drivers)
FROM python:3.10-slim-bullseye

# Set environment variables to prevent Python from writing .pyc files
# and to ensure logs are flushed to the console immediately
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# ----------------------------------------------------------------------
# INSTALL SYSTEM DEPENDENCIES & MICROSOFT ODBC DRIVER 18
# ----------------------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gnupg2 \
    build-essential \
    unixodbc-dev \
    && curl https://packages.microsoft.com/keys/microsoft.asc | apt-key add - \
    && curl https://packages.microsoft.com/config/debian/11/prod.list > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y msodbcsql18 \
    && apt-get clean -y \
    && rm -rf /var/lib/apt/lists/*

# Set the working directory inside the container
WORKDIR /app

# ----------------------------------------------------------------------
# INSTALL PYTHON DEPENDENCIES
# ----------------------------------------------------------------------
# Copy requirements first to leverage Docker cache
COPY requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# ----------------------------------------------------------------------
# COPY APPLICATION CODE
# ----------------------------------------------------------------------
# This copies your script, config.json, and any other files in the folder
COPY . .

# ----------------------------------------------------------------------
# RUN THE APPLICATION
# ----------------------------------------------------------------------
# Ensure this matches your actual script name
CMD ["python", "fabric_pg_data_sync.py"]