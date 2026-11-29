import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.*;
import java.security.*;
import java.security.cert.X509Certificate;
import java.util.*;

// Signs an APK with a keystore using apksig (v1 + v2 schemes), then verifies it.
// usage: Sign <in.apk> <out.apk> <keystore> <alias>   (passwords from env KS_PASS / KEY_PASS)
public class Sign {
    public static void main(String[] a) throws Exception {
        char[] ksPass = System.getenv("KS_PASS").toCharArray();
        String kp = System.getenv("KEY_PASS");
        char[] keyPass = (kp == null || kp.isEmpty()) ? ksPass : kp.toCharArray();
        KeyStore ks = KeyStore.getInstance(a[2].endsWith(".p12") ? "PKCS12" : "JKS");
        try (InputStream in = new FileInputStream(a[2])) {
            try { ks.load(in, ksPass); } catch (IOException e) {
                ks = KeyStore.getInstance("PKCS12");
                try (InputStream in2 = new FileInputStream(a[2])) { ks.load(in2, ksPass); }
            }
        }
        PrivateKey key = (PrivateKey) ks.getKey(a[3], keyPass);
        java.security.cert.Certificate[] chain = ks.getCertificateChain(a[3]);
        List<X509Certificate> certs = new ArrayList<>();
        for (java.security.cert.Certificate c : chain) certs.add((X509Certificate) c);
        ApkSigner.SignerConfig sc = new ApkSigner.SignerConfig.Builder("CERT", key, certs).build();
        new ApkSigner.Builder(Collections.singletonList(sc))
            .setInputApk(new File(a[0])).setOutputApk(new File(a[1]))
            .setMinSdkVersion(24).setV1SigningEnabled(false).setV2SigningEnabled(true).build().sign();
        ApkVerifier.Result r = new ApkVerifier.Builder(new File(a[1])).setMinCheckedPlatformVersion(24).build().verify();
        System.out.println("verified=" + r.isVerified() + " v1=" + r.isVerifiedUsingV1Scheme() + " v2=" + r.isVerifiedUsingV2Scheme());
        for (ApkVerifier.IssueWithParams e : r.getErrors()) System.out.println("ERROR " + e);
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] d = md.digest(certs.get(0).getEncoded());
        StringBuilder sb = new StringBuilder();
        for (byte b : d) sb.append(String.format("%02x", b));
        System.out.println("cert_sha256=" + sb);
    }
}
