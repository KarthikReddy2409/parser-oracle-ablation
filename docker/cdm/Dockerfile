# CDM / OmniDocBench evaluation runtime, built from official sources only.
# Mirrors the "verified versions" in OmniDocBench README: Ubuntu 22.04 (gs 9.55.0), ImageMagick 7.1.1-47 (source),
# TeX Live 2025 (TUG historic archive, sha512-verified), Python 3.10 (Ubuntu 22.04 system python) + official pinned deps.
# Native arm64 on Apple Silicon (no emulation). Build: docker build -t omnidocbench-eval-local docker/cdm
FROM ubuntu:22.04@sha256:076e7bf82319619f28dd0aa9c02ab34b055ad37100395b4f49a2ffba04fb5e11
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates wget perl xz-utils make gcc g++ pkg-config \
      ghostscript libgs-dev gsfonts \
      libltdl-dev libjpeg-dev libpng-dev libtiff-dev libwebp-dev libfreetype6-dev libfontconfig1-dev \
      python3.10 python3.10-venv python3-pip \
    && rm -rf /var/lib/apt/lists/*

# ImageMagick 7.1.1-47 from the official GitHub tag; sha256 pinned by us (computed 2026-11-09).
ARG IM_SHA256=818e21a248986f15a6ba0221ab3ccbaed3d3abee4a6feb4609c6f2432a30d7ed
RUN cd /tmp && wget -q -O im.tgz https://github.com/ImageMagick/ImageMagick/archive/refs/tags/7.1.1-47.tar.gz \
    && echo "${IM_SHA256}  im.tgz" | sha256sum -c - \
    && tar xzf im.tgz && cd ImageMagick-7.1.1-47 \
    && ./configure --with-modules --enable-shared --with-gslib --with-gs-font-dir=/usr/share/fonts/type1/gsfonts --prefix=/usr/local \
    && make -j"$(nproc)" && make install && ldconfig \
    && sed -i 's|<policy domain="coder" rights="none" pattern="PDF" />|<policy domain="coder" rights="read\|write" pattern="PDF" />|' \
         "$(find /usr/local/etc/ImageMagick-7 -name policy.xml | head -1)" \
    && rm -rf /tmp/im.tgz /tmp/ImageMagick-7.1.1-47 && magick --version | head -1

# TeX Live 2025: installer from the TUG historic archive (CTAN's current tlnet is TL2026); sha512 from the same archive.
# scheme-basic + only the packages CDM needs (amsmath, upgreek, booktabs, multirow, xcolor, geometry, CJK + gkai fonts).
ARG TL_SHA512=a307d7d11bcbd1f054ad0b0d476f7f12bc1a40d07445020edef8713b44453831d18a2f1722c3d2b0ea2e4fe6c06183a79d1c4049495113f412a9f5a570a8614d
ENV TL_REPO=https://ftp.math.utah.edu/pub/tex/historic/systems/texlive/2025/tlnet-final
RUN cd /tmp && wget -q -O tl.tgz "$TL_REPO/install-tl-unx.tar.gz" \
    && echo "${TL_SHA512}  tl.tgz" | sha512sum -c - \
    && tar xzf tl.tgz && cd install-tl-* \
    && printf 'selected_scheme scheme-basic\nTEXDIR /usr/local/texlive/2025\nTEXMFLOCAL /usr/local/texlive/texmf-local\nTEXMFSYSCONFIG /usr/local/texlive/2025/texmf-config\nTEXMFSYSVAR /usr/local/texlive/2025/texmf-var\ninstopt_adjustpath 0\ninstopt_adjustrepo 0\ntlpdbopt_install_docfiles 0\ntlpdbopt_install_srcfiles 0\n' > /tmp/tl.profile \
    && ./install-tl --no-interaction --profile /tmp/tl.profile --repository "$TL_REPO" \
    && rm -rf /tmp/tl.tgz /tmp/install-tl-*
ENV PATH=/usr/local/texlive/2025/bin/aarch64-linux:/usr/local/texlive/2025/bin/x86_64-linux:$PATH
RUN tlmgr --repository "$TL_REPO" install latex-bin latexconfig amsmath amsfonts was booktabs multirow xcolor geometry graphics graphics-def tools cjk cjkutils arphic l3kernel l3packages \
    && pdflatex --version | head -1 && kpsewhich CJK.sty c70gkai.fd amsmath.sty upgreek.sty booktabs.sty multirow.sty

# Official evaluation toolkit deps (versions pinned in eval.in, copied from the official pyproject.toml at commit 0604d98).
COPY eval.in /tmp/eval.in
RUN python3.10 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r /tmp/eval.in && /opt/venv/bin/pip freeze > /opt/venv-freeze.txt
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /workspace
