package lab.motion;

import android.content.Context;
import java.io.*;
import java.security.*;
import java.security.cert.*;
import java.net.*;
import javax.net.ssl.*;

final class Cloud {
    private static SSLSocketFactory factory;
    static synchronized SSLSocketFactory factory(Context context) throws IOException {
        if(factory!=null)return factory;
        try(InputStream input=context.getResources().openRawResource(R.raw.cloud)){
            KeyStore store=KeyStore.getInstance(KeyStore.getDefaultType());
            store.load(null,null);
            store.setCertificateEntry("cloud",CertificateFactory.getInstance("X.509").generateCertificate(input));
            TrustManagerFactory tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
            tm.init(store);
            SSLContext ssl=SSLContext.getInstance("TLS");
            ssl.init(null,tm.getTrustManagers(),null);
            return factory=ssl.getSocketFactory();
        }catch(GeneralSecurityException e){throw new IOException(e);}
    }
    static File key(Context c){return new File(c.getFilesDir(),"pair");}
    static Socket connect(Context c,String channel) throws IOException {
        String token;
        try(BufferedReader r=new BufferedReader(new FileReader(key(c)))){token=r.readLine();}
        SSLSocket sock=(SSLSocket)factory(c).createSocket();
        try{
            sock.connect(new InetSocketAddress("117.50.85.216",443),6000);
            sock.setSoTimeout(8000);
            sock.startHandshake();
            ((X509Certificate)sock.getSession().getPeerCertificates()[0]).checkValidity();
            sock.getOutputStream().write((token+"\n"+channel+"\n").getBytes("UTF-8"));
            if(sock.getInputStream().read()!='K')throw new IOException("配对码无效");
            return sock;
        }catch(CertificateException ex){sock.close();throw new IOException(ex);}catch(IOException ex){sock.close();throw ex;}
    }
}

