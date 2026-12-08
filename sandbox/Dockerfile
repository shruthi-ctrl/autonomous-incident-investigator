# Test-runner image for patch validation. Tests run with NO network, so pytest must be baked in here.
FROM python:3.12-slim
RUN pip install --no-cache-dir pytest==8.3.4
RUN useradd -m runner
USER runner
