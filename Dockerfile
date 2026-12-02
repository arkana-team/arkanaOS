# Override this (e.g. --build-arg ARCHLINUX_IMAGE=archlinux@sha256:...) to pin
# the builder base image for reproducible builds. archlinux:latest is a rolling
# tag and mutates silently on a rolling distro.
ARG ARCHLINUX_IMAGE=archlinux:latest
FROM ${ARCHLINUX_IMAGE}

ENV PACMAN_NOCONFIRM=1
ENV CFLAGS="-O2 -pipe -std=gnu17"
ENV CXXFLAGS="-O2 -pipe -std=gnu++17"
ENV LDFLAGS="-fuse-ld=mold -Wl,-O1 -Wl,--as-needed"
ENV RUSTFLAGS="-C link-arg=-fuse-ld=mold"
ENV PATH="/usr/lib/ccache/bin:$PATH"
ENV CCACHE_COMPRESS=1
ENV CCACHE_SLOPPINESS=include_file_ctime,include_file_mtime,time_macros

# If set to 1, the builder won't exit on success, and you'll be able to make further changes.
ENV ARKANA_NO_SUCCESSFUL_EXIT=0

RUN yes | pacman -Syu --noconfirm && \
    yes | pacman -S --noconfirm --needed \
        base-devel \
        coreutils \
        git \
        curl \
        util-linux \
        sudo \
        rsync \
        squashfs-tools \
        xorriso \
        grub \
        dosfstools \
        mtools \
        libisoburn \
        strace \
        wget \
        ccache \
        mold \
        meson \
        ninja \
        cmake \
        docbook-xml \
        docbook-xsl \
        gperf \
        python-jinja \
        libaio \
        libndp \
        polkit \
        libnewt \
        libnvme \
        glib2-devel \
        lzip \
        python-pip \
        python-setuptools \
        help2man \
        xorgproto \
        xtrans \
        pixman \
        libxkbfile \
        libxfont2 \
        xorg-font-util \
        libxcvt \
        mesa \
        libepoxy \
        libmd \
        glslang \
        rust \
        rust-bindgen \
        libclc \
        python-mako \
        python-yaml \
        llvm \
        spirv-llvm-translator \
        libxfixes \
        xorg-xrandr \
        cbindgen \
        xorg-mkfontscale \
        xorg-server-devel \
        libevdev \
        mtdev \
        pango \
        libxaw \
        libwacom \
        gtk4 \
        imlib2 \
        gobject-introspection \
        cargo-c \
        nasm \
        python-docutils \
        libinput \
        wayland-protocols \
        seatd \
        libpipewire \
        freerdp \
        xcb-util-cursor \
        expect \
        bc \
        efibootmgr \
        vulkan-headers \
        cpio \
        dbus-glib

RUN useradd -m -s /bin/bash builder && \
    echo "builder ALL=(ALL) NOPASSWD: ALL" | sudo tee /etc/sudoers.d/builder && sudo chmod 440 /etc/sudoers.d/builder

USER builder
WORKDIR /build

# Add a user that D-Bus expects during installation phase
RUN sudo groupadd -r messagebus 2>/dev/null || true
RUN sudo useradd -r -g messagebus -d /var/run/dbus -s /bin/false messagebus 2>/dev/null || true

COPY --chown=builder:builder . /build/arkana

WORKDIR /build/arkana

RUN sudo ln -sf /bin/true /sbin/ldconfig && \
    echo 'tries = 5' | sudo tee -a /etc/wgetrc && \
    echo 'timeout = 30' | sudo tee -a /etc/wgetrc && \
    echo 'read_timeout = 30' | sudo tee -a /etc/wgetrc && \
    echo 'waitretry = 10' | sudo tee -a /etc/wgetrc && \
    echo 'retry_connrefused = on' | sudo tee -a /etc/wgetrc

CMD ["bash", "-c", "set +e; sudo --preserve-env make; ret=$?; \
if [ $ret -eq 130 ]; then \
    if [ -t 0 ]; then \
        echo -ne '\n*** BUILD INTERRUPTED — ENTERING DEBUGGING SHELL ***\nThe build process was interrupted (CTRL+C).\nRun `sudo --preserve-env make` to continue building.\nBuild state is saved in the mounted project directory.\n\n'; \
        bash; sudo --preserve-env make || exit $?; \
    else \
        exit $ret; \
    fi; \
elif [ $ret -ne 0 ]; then \
    if [ -t 0 ]; then \
        echo -ne '\n*** BUILD FAILED — ENTERING DEBUGGING SHELL ***\nThe build process encountered an error and cannot continue.\nFix any errors and run `sudo --preserve-env make` again\nBuild state is saved in the mounted project directory.\n\n'; \
        bash; sudo --preserve-env make || exit $?; \
    else \
        exit $ret; \
    fi; \
elif [ ${ARKANA_NO_SUCCESSFUL_EXIT:-0} -eq 1 ]; then \
    exec bash; \
fi"]
