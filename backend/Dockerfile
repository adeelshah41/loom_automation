FROM python:3.10-slim

WORKDIR /code

# Install system dependencies needed for Oracle Instant Client
RUN apt-get update && \
    (apt-get install -y --no-install-recommends libaio1 || \
     apt-get install -y --no-install-recommends libaio1t64 || \
     apt-get install -y --no-install-recommends libaio-dev) && \
    apt-get install -y --no-install-recommends wget unzip && \
    rm -rf /var/lib/apt/lists/* && \
    (ln -s /usr/lib/x86_64-linux-gnu/libaio.so.1t64 /usr/lib/x86_64-linux-gnu/libaio.so.1 || \
     ln -s /lib/x86_64-linux-gnu/libaio.so.1t64 /lib/x86_64-linux-gnu/libaio.so.1 || \
     true)

# Download and install Oracle Instant Client Basic Lite
RUN mkdir -p /opt/oracle && \
    cd /opt/oracle && \
    wget -q https://download.oracle.com/otn_software/linux/instantclient/1923000/instantclient-basiclite-linux.x64-19.23.0.0.0dbru.zip && \
    unzip instantclient-basiclite-linux.x64-19.23.0.0.0dbru.zip && \
    rm -f instantclient-basiclite-linux.x64-19.23.0.0.0dbru.zip

# Configure ldconfig so libraries are found automatically
RUN echo /opt/oracle/instantclient_19_23 > /etc/ld.so.conf.d/oracle-instantclient.conf && \
    ldconfig

COPY ./requirements.txt /code/requirements.txt
RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt

COPY . .

# Expose the port FastAPI runs on
EXPOSE 8000

# Command to run the application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
