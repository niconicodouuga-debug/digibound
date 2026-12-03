"""APK signing with the apksig library and a private key kept inside the AndroidKeyStore."""
from androidbridge import core

ALIAS = "digibound-clone-signing-key"


def _key_material():
    KeyStore = core.java("java.security.KeyStore")
    store = KeyStore.getInstance("AndroidKeyStore")
    store.load(None)
    if not store.containsAlias(ALIAS):
        KeyProperties = core.java("android.security.keystore.KeyProperties")
        SpecBuilder = core.java("android.security.keystore.KeyGenParameterSpec$Builder")
        X500Principal = core.java("javax.security.auth.x500.X500Principal")
        Generator = core.java("java.security.KeyPairGenerator")
        spec = SpecBuilder(ALIAS, KeyProperties.PURPOSE_SIGN)
        spec.setDigests(["SHA-256", "SHA-1"])
        spec.setSignaturePaddings(["PKCS1"])
        spec.setKeySize(2048)
        spec.setCertificateSubject(X500Principal("CN=Digibound Clone Signer"))
        generator = Generator.getInstance("RSA", "AndroidKeyStore")
        generator.initialize(spec.build())
        generator.generateKeyPair()
    key = store.getKey(ALIAS, None)
    chain = store.getCertificateChain(ALIAS)
    ArrayList = core.java("java.util.ArrayList")
    certs = ArrayList()
    for cert in chain:
        certs.add(core.cast("java.security.cert.X509Certificate", cert))
    return core.cast("java.security.PrivateKey", key), certs


def sign_apk(src, dst):
    """Sign src into dst with APK signature schemes v1, v2 and v3."""
    key, certs = _key_material()
    File = core.java("java.io.File")
    ArrayList = core.java("java.util.ArrayList")
    ConfigBuilder = core.java("com.android.apksig.ApkSigner$SignerConfig$Builder")
    SignerBuilder = core.java("com.android.apksig.ApkSigner$Builder")
    config = ConfigBuilder("digibound", key, certs).build()
    configs = ArrayList()
    configs.add(config)
    builder = SignerBuilder(configs)
    builder.setInputApk(File(src))
    builder.setOutputApk(File(dst))
    builder.setV1SigningEnabled(True)
    builder.setV2SigningEnabled(True)
    builder.setV3SigningEnabled(True)
    builder.build().sign()
