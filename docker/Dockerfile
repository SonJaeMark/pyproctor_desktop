# syntax=docker/dockerfile:1
# Dev-only image. The Windows .exe is built on Windows (see .github/workflows/build-windows.yml);
# PyInstaller cannot cross-compile from Linux.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /workspace

# slim images ship Python without the Tk runtime, so install it (+ X11 test tools and a font).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libtk8.6 \
        x11-apps \
        fonts-dejavu-core \
        git \
        openssh-client \
        sudo \
    && rm -rf /var/lib/apt/lists/*

ARG USERNAME=vscode
ARG USER_UID=1000
ARG USER_GID=$USER_UID
RUN groupadd --gid $USER_GID $USERNAME \
    && useradd --uid $USER_UID --gid $USER_GID -m $USERNAME \
    && echo "$USERNAME ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/$USERNAME \
    && chmod 0440 /etc/sudoers.d/$USERNAME \
    && chown -R $USERNAME:$USERNAME /workspace

USER $USERNAME
