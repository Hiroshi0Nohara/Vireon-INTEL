
{ pkgs }: {
  deps = [
    pkgs.python311
    pkgs.python311Packages.pip
    pkgs.python311Packages.setuptools
    pkgs.python311Packages.wheel
    (pkgs.writeShellScriptBin "python" ''
      exec ${pkgs.python311}/bin/python3 "$@"
    '')
    pkgs.tor
    pkgs.chromium
    pkgs.chromedriver
    pkgs.firefox
    pkgs.geckodriver
    pkgs.curl
    pkgs.wget
    pkgs.git
    pkgs.sqlite
    pkgs.postgresql
    pkgs.redis
    pkgs.nodejs_18
    pkgs.yarn
    pkgs.imagemagick
    pkgs.ffmpeg
    pkgs.tesseract
    pkgs.poppler_utils
    pkgs.pandoc
    pkgs.wkhtmltopdf
    pkgs.ghostscript
    pkgs.libxml2
    pkgs.libxslt
    pkgs.zlib
    pkgs.libjpeg
    pkgs.libpng
    pkgs.freetype
    pkgs.fontconfig
    pkgs.cairo
    pkgs.pango
    pkgs.gdk-pixbuf
    pkgs.gtk3
    pkgs.glib
    pkgs.pkg-config
    pkgs.gcc
    pkgs.gnumake
    pkgs.openssl
    pkgs.libffi
    pkgs.expat
    pkgs.xorg.libX11
    pkgs.xorg.libXext
    pkgs.xorg.libXrender
    pkgs.xorg.libXtst
    pkgs.xorg.libXrandr
    pkgs.xorg.libXi
    pkgs.xorg.libXcursor
    pkgs.xorg.libXdamage
    pkgs.xorg.libXfixes
    pkgs.xorg.libXcomposite
    pkgs.xorg.libXss
    pkgs.xorg.libXScrnSaver
    pkgs.nss
    pkgs.nspr
    pkgs.dbus
    pkgs.cups
    pkgs.libdrm
    pkgs.mesa
    pkgs.vulkan-loader
    pkgs.xvfb-run
    pkgs.procps
    pkgs.netcat
    pkgs.lsof
    pkgs.htop
  ];

  env = {
    PYTHON_LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [
      pkgs.stdenv.cc.cc.lib
      pkgs.zlib
      pkgs.glib
      pkgs.xorg.libX11
      pkgs.openssl
      pkgs.libffi
      pkgs.ncurses
    ];
    
    PYTHONPATH = "${pkgs.python311}/lib/python3.11/site-packages:$PYTHONPATH";
    
    # Tor configuration
    TOR_BINARY = "${pkgs.tor}/bin/tor";
    
    # Chrome/Chromium configuration
    CHROME_BINARY = "${pkgs.chromium}/bin/chromium";
    CHROMEDRIVER_BINARY = "${pkgs.chromedriver}/bin/chromedriver";
    
    # Firefox configuration  
    FIREFOX_BINARY = "${pkgs.firefox}/bin/firefox";
    GECKODRIVER_BINARY = "${pkgs.geckodriver}/bin/geckodriver";
    
    # Display configuration for headless browsers
    DISPLAY = ":99";
    
    # SSL certificates
    SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
    SSL_CERT_DIR = "${pkgs.cacert}/etc/ssl/certs";
    
    # Additional environment variables
    LC_ALL = "C.UTF-8";
    LANG = "C.UTF-8";
  };
}
