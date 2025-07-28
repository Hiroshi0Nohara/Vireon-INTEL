
{ pkgs }: {
  deps = [
    # Python environment
    pkgs.python311
    pkgs.python311Packages.pip
    pkgs.python311Packages.setuptools
    pkgs.python311Packages.wheel
    pkgs.python311Packages.virtualenv
    
    # Create python symlink
    (pkgs.writeShellScriptBin "python" ''
      exec ${pkgs.python311}/bin/python3 "$@"
    '')
    
    # Tor and proxy tools
    pkgs.tor
    pkgs.privoxy
    pkgs.polipo
    
    # Web browsers and drivers
    pkgs.chromium
    pkgs.chromedriver
    pkgs.firefox
    pkgs.geckodriver
    
    # Network tools
    pkgs.curl
    pkgs.wget
    pkgs.netcat
    pkgs.nmap
    pkgs.whois
    pkgs.dig
    
    # Development tools
    pkgs.git
    pkgs.vim
    pkgs.htop
    pkgs.lsof
    pkgs.procps
    pkgs.tree
    
    # Database tools
    pkgs.sqlite
    pkgs.postgresql
    pkgs.redis
    
    # Media processing
    pkgs.imagemagick
    pkgs.ffmpeg
    pkgs.tesseract
    pkgs.poppler_utils
    
    # Document processing
    pkgs.pandoc
    pkgs.wkhtmltopdf
    pkgs.ghostscript
    
    # System libraries
    pkgs.openssl
    pkgs.libffi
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
    pkgs.expat
    
    # X11 libraries for headless browsing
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
    pkgs.xvfb-run
    
    # Additional libraries
    pkgs.nss
    pkgs.nspr
    pkgs.dbus
    pkgs.cups
    pkgs.libdrm
    pkgs.mesa
    pkgs.vulkan-loader
    pkgs.ncurses
    
    # XML processing
    pkgs.libxml2
    pkgs.libxslt
    
    # Node.js for some tools
    pkgs.nodejs_18
    pkgs.yarn
  ];

  env = {
    # Python configuration
    PYTHONPATH = "${pkgs.python311}/lib/python3.11/site-packages";
    PYTHON_LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [
      pkgs.stdenv.cc.cc.lib
      pkgs.zlib
      pkgs.glib
      pkgs.xorg.libX11
      pkgs.openssl
      pkgs.libffi
      pkgs.ncurses
    ];
    
    # Tor configuration
    TOR_BINARY = "${pkgs.tor}/bin/tor";
    TOR_DATA_DIR = "/tmp/tor_data";
    TOR_PROXY_HOST = "127.0.0.1";
    TOR_PROXY_PORT = "9050";
    TOR_CONTROL_PORT = "9051";
    
    # Browser configuration
    CHROME_BINARY = "${pkgs.chromium}/bin/chromium";
    CHROMEDRIVER_BINARY = "${pkgs.chromedriver}/bin/chromedriver";
    FIREFOX_BINARY = "${pkgs.firefox}/bin/firefox";
    GECKODRIVER_BINARY = "${pkgs.geckodriver}/bin/geckodriver";
    
    # Display configuration for headless browsing
    DISPLAY = ":99";
    XVFB_WHD = "1920x1080x24";
    
    # SSL configuration
    SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
    SSL_CERT_DIR = "${pkgs.cacert}/etc/ssl/certs";
    REQUESTS_CA_BUNDLE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
    
    # Locale configuration
    LC_ALL = "C.UTF-8";
    LANG = "C.UTF-8";
    
    # Application configuration
    FLASK_APP = "app.py";
    FLASK_ENV = "development";
    
    # Database URLs
    DATABASE_URL = "sqlite:///vireon_intel.db";
    
    # Security
    SECRET_KEY = "vireon-intel-development-key-change-in-production";
    
    # Paths
    PATH = "${pkgs.python311}/bin:${pkgs.tor}/bin:${pkgs.chromium}/bin:${pkgs.firefox}/bin:$PATH";
    LD_LIBRARY_PATH = "${pkgs.lib.makeLibraryPath [
      pkgs.stdenv.cc.cc.lib
      pkgs.zlib
      pkgs.glib
      pkgs.xorg.libX11
      pkgs.openssl
      pkgs.libffi
      pkgs.ncurses
    ]}:$LD_LIBRARY_PATH";
  };
}
