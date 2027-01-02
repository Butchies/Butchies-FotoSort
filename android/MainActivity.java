package de.butchies.fotosort;
import android.app.Activity;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import android.graphics.*;
import android.text.*;
import android.net.Uri;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import javax.net.ssl.HttpsURLConnection;
import java.net.URL;
import org.json.*;

public class MainActivity extends Activity {
 final List<Uri> selection=new ArrayList<>();
 volatile boolean sending;
 boolean uploadMode,picking;
 TextView uploadInfo;
 LinearLayout previews;
 Button backupButton,galleryButton;
 ProgressBar progress;
 void verify(int s){
  pool.execute(()->{
   try{
    HttpsURLConnection c=connect("upload/check",s);
    c.disconnect();
    runOnUiThread(()->{if(session==s)transfer();});
   }catch(Exception e){runOnUiThread(()->{if(session==s)login("Upload-Schlüssel, NAS-Version und Verbindung prüfen.");});}
  });
 }
 void transfer(){
  uploadMode=true;
  root.removeAllViews();
  LinearLayout top=new LinearLayout(this);
  top.addView(label("Handy-Backup",22),new LinearLayout.LayoutParams(0,-2,1));
  top.addView(button(account==null?"Abmelden":"Zurück",()->{if(!sending)leave();}));
  root.addView(top);
  ScrollView scroll=new ScrollView(this);
  root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
  LinearLayout body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);scroll.addView(body);
  body.addView(label("Originale bleiben auf dem Handy. Nur ausgewählte Fotos und Videos werden übertragen. Maximal 1 GiB je Datei.",15));
  body.addView(button("＋ Fotos und Videos auswählen",()->{
   if(sending)return;
   android.content.Intent pick=new android.content.Intent(android.content.Intent.ACTION_OPEN_DOCUMENT);
   pick.addCategory(android.content.Intent.CATEGORY_OPENABLE);
   pick.setType("*/*");pick.putExtra(android.content.Intent.EXTRA_MIME_TYPES,new String[]{"image/*","video/*"});
   pick.putExtra(android.content.Intent.EXTRA_ALLOW_MULTIPLE,true);
   picking=true;startActivityForResult(pick,42);
  }));
  HorizontalScrollView strip=new HorizontalScrollView(this);
  previews=new LinearLayout(this);strip.addView(previews);body.addView(strip);
  uploadInfo=label("Noch keine Auswahl",15);body.addView(uploadInfo);
  progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
  progress.setMax(100);body.addView(progress,-1,dp(16));
  body.addView(label("Privates Backup",19));
  body.addView(label("Separat auf dem NAS sichern. Diese Kopien erscheinen in keiner Fotothek.",14));
  backupButton=button("Nur sichern",()->send(false));body.addView(backupButton);
  body.addView(label("Galerie-Freigabe",19));
  body.addView(label("Auswahl als eigene Kopie in den Galerie-Eingang übertragen. Für ein Backup zuerst oben sichern.",14));
  galleryButton=button("Zur Galerie hinzufügen",()->new android.app.AlertDialog.Builder(this)
   .setTitle("Für die Fotothek freigeben?")
   .setMessage(selection.size()+" Dateien einschließlich GPS und Aufnahmedaten in die NAS-Fotothek übertragen? Dort sind sie beim nächsten Scan sichtbar.")
   .setNegativeButton("Abbrechen",null).setPositiveButton("Freigeben",(d,w)->send(true)).show());
  body.addView(galleryButton);buttons();
 }
 void buttons(){
  backupButton.setEnabled(!sending&&!selection.isEmpty());galleryButton.setEnabled(!sending&&!selection.isEmpty());
 }
 protected void onActivityResult(int request,int result,android.content.Intent data){
  super.onActivityResult(request,result,data);picking=false;
  if(!uploadMode||sending||request!=42||result!=RESULT_OK||data==null)return;
  LinkedHashSet<Uri> picked=new LinkedHashSet<>();
  android.content.ClipData items=data.getClipData();
  if(items!=null)for(int i=0;i<items.getItemCount();i++)picked.add(items.getItemAt(i).getUri());
  if(data.getData()!=null)picked.add(data.getData());
  selection.clear();previews.removeAllViews();progress.setProgress(0);
  for(Uri uri:picked){
   if(uri==null||!"content".equals(uri.getScheme()))continue;
   selection.add(uri);
   ImageView img=new ImageView(this);img.setScaleType(ImageView.ScaleType.CENTER_CROP);
   img.setImageResource(android.R.drawable.ic_media_play);img.setPadding(4,4,4,4);
   img.setContentDescription("Aus Auswahl entfernen");
   previews.addView(img,dp(86),dp(90));
   img.setOnClickListener(v->{if(!sending){selection.remove(uri);previews.removeView(img);countPicked();}});
   int s=session;
   if(selection.size()<=80)pool.execute(()->{
    if(session!=s)return;
    try{
     if(android.os.Build.VERSION.SDK_INT>=29){
      Bitmap b=getContentResolver().loadThumbnail(uri,new android.util.Size(180,180),null);
      runOnUiThread(()->{if(session==s)img.setImageBitmap(b);});
     }else{
      BitmapFactory.Options opts=new BitmapFactory.Options();opts.inSampleSize=32;
      try(InputStream in=getContentResolver().openInputStream(uri)){
       Bitmap b=BitmapFactory.decodeStream(in,null,opts);
       if(b!=null)runOnUiThread(()->{if(session==s)img.setImageBitmap(b);});
      }
     }
    }catch(Exception ignored){}
   });
  }
  countPicked();
 }
 void countPicked(){buttons();uploadInfo.setText(selection.size()+" ausgewählt · Antippen zum Entfernen");}
 void send(boolean gallery){
  if(sending||selection.isEmpty())return;
  sending=true;buttons();int s=session;
  List<Uri> batch=new ArrayList<>(selection);
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
  pool.execute(()->{
   int done=0,duplicates=0,failed=0;String last="";
   for(int i=0;i<batch.size()&&session==s;i++){
    String prefix=(gallery?"Galerie":"Backup")+" · "+(i+1)+" von "+batch.size();
    runOnUiThread(()->{if(session!=s)return;progress.setProgress(0);uploadInfo.setText(prefix+" · Prüfsumme …");});
    try{
     if(upload(batch.get(i),gallery,s,prefix))duplicates++;
     done++;
    }catch(Exception ex){
     failed++;last=ex.getMessage();
     if(!Arrays.asList("401","413","415","422","507").contains(last))last="Datei oder Verbindung prüfen";
    }
   }
   String summary=(gallery?"Galerie":"Backup")+" · "+done+" bestätigt, davon "+duplicates+" bereits vorhanden · "+failed+" Fehler"+(failed>0?" ("+last+")":"");
   runOnUiThread(()->{if(s!=session)return;sending=false;buttons();uploadInfo.setText(summary);
    getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);});
  });
 }
 boolean upload(Uri uri,boolean gallery,int s,String prefix)throws Exception{
  java.security.MessageDigest hash=java.security.MessageDigest.getInstance("SHA-256");
  byte[] buf=new byte[131072];long size=0;
  try(InputStream in=getContentResolver().openInputStream(uri)){
   int n;while((n=in.read(buf))!=-1){
    if(session!=s)throw new IOException();
    size+=n;if(size>1073741824L)throw new IOException("413");
    hash.update(buf,0,n);
   }
  }
  if(size==0)throw new IOException("415");
  StringBuilder hex=new StringBuilder();for(byte b:hash.digest())hex.append(String.format(Locale.ROOT,"%02x",b&255));
  HttpsURLConnection c=connection("upload",s);
  try{
   c.setRequestMethod("POST");c.setDoOutput(true);c.setFixedLengthStreamingMode(size);c.setReadTimeout(240000);
   c.setRequestProperty("Content-Type","application/octet-stream");
   try(android.database.Cursor cursor=getContentResolver().query(uri,new String[]{android.provider.OpenableColumns.DISPLAY_NAME},null,null,null)){
    if(cursor!=null&&cursor.moveToFirst()){
     String stem=cursor.getString(0).replaceFirst("[.][^.]+$","").replaceAll("[^A-Za-z0-9_-]","_");
     c.setRequestProperty("X-Name",stem.substring(0,Math.min(80,stem.length())));
    }
   }catch(Exception ignored){}
   c.setRequestProperty("X-SHA256",hex.toString());c.setRequestProperty("X-Destination",gallery?"gallery":"backup");
   try(InputStream in=getContentResolver().openInputStream(uri);OutputStream out=c.getOutputStream()){
    int n,prev=-1;long sent=0;
    while((n=in.read(buf))!=-1){
     if(s!=session)throw new IOException();
     out.write(buf,0,n);sent+=n;
     int pct=(int)(sent*100/size);
     if(prev!=pct){prev=pct;runOnUiThread(()->{if(session!=s)return;progress.setProgress(pct);uploadInfo.setText(prefix+" · "+pct+" %"+(pct==100?" · NAS prüft …":""));});}
    }
   }
   int code=c.getResponseCode();if(code!=200)throw new IOException(""+code);
   try(BufferedReader in=new BufferedReader(new InputStreamReader(c.getInputStream(),"UTF-8"))){
    JSONObject ack=new JSONObject(in.readLine());
    if(!hex.toString().equals(ack.getString("sha256")))throw new IOException("422");
    return ack.getBoolean("duplicate");
   }
  }finally{c.disconnect();}
 }
 final ExecutorService pool=Executors.newFixedThreadPool(4);
 final android.util.LruCache<String,Bitmap> cache=new android.util.LruCache<String,Bitmap>(80);
 final List<JSONObject> all=new ArrayList<>(),shown=new ArrayList<>();
 LinearLayout root;
 volatile String base="",token="",query="";
 TextView status;
 GridView grid;
 BaseAdapter adapter;
 int mode=0;volatile int session=0;
 boolean viewing;
 int dp(int n){return Math.round(getResources().getDisplayMetrics().density*n);}
 TextView label(String text,int size){
  TextView v=new TextView(this);v.setText(text);v.setTextSize(size);v.setTextColor(0xff142e36);v.setPadding(8,14,8,14);return v;
 }
 Button button(String text,Runnable action){
  Button b=new Button(this);b.setText(text);b.setAllCaps(false);
  android.graphics.drawable.GradientDrawable bg=new android.graphics.drawable.GradientDrawable();
  bg.setColor(0xffe2f5f4);bg.setCornerRadius(dp(22));b.setBackground(bg);b.setAlpha(1f);b.setTextColor(0xff006f77);b.setOnClickListener(v->action.run());return b;
 }
 protected void onCreate(Bundle b){
  super.onCreate(b);
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);
  root.setBackgroundColor(Color.WHITE);root.setFitsSystemWindows(true);root.setPadding(dp(12),dp(22),dp(12),dp(16));
  setContentView(root);login("");
 }
 JSONObject account;
 long expiry;
 boolean dashboard;
 android.os.CancellationSignal signal;
 static final String ALIAS="FotoSortSession";
 LinearLayout page(String title){
  root.removeAllViews();
  ScrollView scroll=new ScrollView(this);
  LinearLayout body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);
  scroll.addView(body);root.addView(scroll,-1,-1);
  TextView brand=label("Butchies FotoSort",26);brand.setTextColor(0xff007781);
  body.addView(brand);body.addView(label(title,20));return body;
 }
 EditText field(LinearLayout body,String hint,boolean secret){
  EditText e=new EditText(this);e.setSingleLine();e.setHint(hint);
  if(secret)e.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
  body.addView(e);return e;
 }
 void login(String note){
  sending=false;getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);session++;if(signal!=null)signal.cancel();account=null;dashboard=false;uploadMode=false;viewing=false;
  all.clear();shown.clear();selection.clear();cache.evictAll();token="";query="";mode=0;
  LinearLayout body=page("Unterwegs anmelden");
  EditText host=field(body,"Servername",false);host.setText(getPreferences(0).getString("host",""));
  EditText mail=field(body,"E-Mail-Adresse",false);mail.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
  mail.setText(getPreferences(0).getString("email",""));
  EditText password=field(body,"Passwort oder Startpasswort",true);
  TextView info=label(note,14);body.addView(info);
  if(getPreferences(0).contains("sealed"))body.addView(button("Mit Fingerabdruck öffnen",()->finger(false)));
  body.addView(button("Anmelden",()->enter(host,mail,password,"login",info)));
  body.addView(button("Passwort vergessen? E-Mail senden",()->enter(host,mail,password,"reset",info)));
  body.addView(label("Erste Anmeldung oder Passwort zurücksetzen",18));
  body.addView(label("Das Startpasswort aus der E-Mail gilt einmalig für eine Stunde.",14));
  body.addView(button("Startpasswort anfordern",()->enter(host,mail,password,"start",info)));
  body.addView(button("Startpasswort verwenden",()->enter(host,mail,password,"activate",info)));
  body.addView(button("Älterer Server · Schlüssel",()->legacy("")));
 }
 void enter(EditText host,EditText mail,EditText pass,String action,TextView info){
  String h=host.getText().toString().trim().replaceFirst("^https://","").replaceFirst("(:8931)?(/fotosort)?/?$","");
  String email=mail.getText().toString().trim();
  if(!h.matches("[A-Za-z0-9.-]+")||!email.contains("@")){info.setText("Server und E-Mail prüfen");return;}
  base="https://"+h+":8931/fotosort/";session++;
  getPreferences(0).edit().putString("host",h).putString("email",email).apply();
  Map<String,String> args=new HashMap<>();args.put("email",email);
  if(!action.equals("start")&&!action.equals("reset"))args.put("password",pass.getText().toString());
  if(action.equals("activate")){passwordPage(args);return;}
  call(action,args,info);
 }
 void passwordPage(Map<String,String> args){
  boolean change=args==null;
  LinearLayout body=page(change?"Einstellungen · Passwort ändern":"Eigenes Passwort festlegen");
  EditText old=change?field(body,"Aktuelles Passwort",true):null;
  EditText a=field(body,"Neues Passwort · mindestens 12 Zeichen",true),b=field(body,"Passwort wiederholen",true);
  TextView info=label("",14);body.addView(info);
  body.addView(button("Passwort bestätigen",()->{
   String v=a.getText().toString();
   if(v.length()<12||!v.equals(b.getText().toString())){info.setText("Länge und Wiederholung prüfen.");return;}
   Map<String,String> data=change?new HashMap<>():args;
   if(change)data.put("password",old.getText().toString());
   data.put("new",v);call(change?"change":"activate",data,info);
  }));
  body.addView(button("Zurück",()->{if(change)menu();else login("");}));
 }
 void call(String action,Map<String,String> args,TextView info){
  int s=session;byte[] data=new JSONObject(args).toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
  info.setText("Verbindung wird geprüft …");
  pool.execute(()->{
   try{
    HttpsURLConnection c=connection("account/"+action,s);
    JSONObject result;
    try{
     c.setDoOutput(true);c.setRequestMethod("POST");c.setRequestProperty("Content-Type","application/json");
     c.setFixedLengthStreamingMode(data.length);
     try(OutputStream out=c.getOutputStream()){out.write(data);}
     int code=c.getResponseCode();if(code!=200)throw new IOException(""+code);
     try(BufferedReader in=new BufferedReader(new InputStreamReader(c.getInputStream(),"UTF-8"))){
      result=new JSONObject(in.readLine());
     }
    }finally{c.disconnect();}
    runOnUiThread(()->{
     if(s!=session)return;
     if(action.equals("start")||action.equals("reset")){info.setText("Bei passendem Konto bitte Postfach prüfen. Code oben eingeben und Startpasswort verwenden. Erneut nach 2 Minuten möglich.");return;}
     if(action.equals("change")||action.equals("logout")){forget();login(action.equals("change")?"Passwort geändert. Bitte neu anmelden.":"Abgemeldet");return;}
     account=result;
     if(!action.equals("status")){forget();token=result.optString("token");}session++;int activeSession=session;
     expiry=android.os.SystemClock.elapsedRealtime()+result.optLong("seconds")*1000;
     root.postDelayed(()->{if(session==activeSession)expired();},result.optLong("seconds")*1000);
     menu();
     if(!action.equals("status")&&canFinger())new android.app.AlertDialog.Builder(this)
      .setTitle("Fingerabdruck einrichten?").setMessage("Diese Sitzung bis zum Ablauf nach 24 Stunden auf diesem Handy öffnen.")
      .setNegativeButton("Später",null).setPositiveButton("Einrichten",(d,w)->finger(true)).show();
    });
   }catch(Exception e){
    runOnUiThread(()->{if(s!=session)return;
     if(action.equals("logout")||action.equals("status")){forget();login("Sitzung lokal beendet. Serverstatus prüfen.");return;}
     String error=String.valueOf(e.getMessage());
     info.setText(error.equals("429")?"Zu viele Versuche. Bitte 10 Minuten warten.":error.equals("503")?"Konten oder Mailversand auf dem NAS prüfen.":error.equals("401")?"Passwort falsch oder abgelaufen.":"Eingabe, Server und Verbindung prüfen.");
    });
   }
  });
 }
 void expired(){
  if(account!=null&&android.os.SystemClock.elapsedRealtime()>=expiry){forget();login("24 Stunden abgelaufen. Bitte erneut anmelden.");}
 }
 protected void onStop(){
  super.onStop();
  if(account!=null&&!sending&&!picking&&getPreferences(0).contains("sealed"))login("Sitzung gesperrt");
 }
 protected void onResume(){super.onResume();expired();}
 void menu(){
  expired();if(account==null)return;
  dashboard=true;viewing=false;uploadMode=false;selection.clear();
  LinearLayout body=page("Unterwegs");
  body.addView(label(account.optString("email"),16));
  body.addView(label("Sitzung bis "+java.text.DateFormat.getDateTimeInstance(3,3).format(new Date(System.currentTimeMillis()+expiry-android.os.SystemClock.elapsedRealtime())),14));
  String rights=account.optString("rights");
  if(rights.contains("gallery"))body.addView(button("Freigegebene Galerie",()->{dashboard=false;all.clear();shown.clear();cache.evictAll();gallery();load(0,session);}));
  if(rights.contains("upload"))body.addView(button("Handy-Backup und Galerie-Freigabe",()->{dashboard=false;transfer();}));
  body.addView(label("Einstellungen",18));
  body.addView(button("Passwort ändern",()->{dashboard=false;passwordPage(null);}));
  if(canFinger())body.addView(button("Fingerabdruck einrichten",()->finger(true)));
  if(getPreferences(0).contains("sealed"))body.addView(button("Fingerabdruck deaktivieren",()->{forget();menu();}));
  TextView info=label("",14);body.addView(info);
  body.addView(button("Abmelden",()->call("logout",new HashMap<>(),info)));
 }
 void forget(){
  getPreferences(0).edit().remove("sealed").remove("origin").apply();
  try{java.security.KeyStore store=java.security.KeyStore.getInstance("AndroidKeyStore");store.load(null);store.deleteEntry(ALIAS);}catch(Exception ignored){}
 }
 boolean canFinger(){
  try{return getSystemService(android.hardware.fingerprint.FingerprintManager.class).hasEnrolledFingerprints();}catch(Exception e){return false;}
 }
 void finger(boolean setup){
  try{
   if(!canFinger())throw new IOException();
   java.security.KeyStore store=java.security.KeyStore.getInstance("AndroidKeyStore");store.load(null);
   if(setup){
    forget();
    java.security.KeyPairGenerator gen=java.security.KeyPairGenerator.getInstance("RSA","AndroidKeyStore");
    gen.initialize(new android.security.keystore.KeyGenParameterSpec.Builder(ALIAS,3)
     .setEncryptionPaddings("OAEPPadding").setDigests("SHA-256","SHA-1").setUserAuthenticationRequired(true).build());
    gen.generateKeyPair();
   }
   String origin=setup?base:getPreferences(0).getString("origin","");
   javax.crypto.Cipher cipher=javax.crypto.Cipher.getInstance("RSA/ECB/OAEPWithSHA-256AndMGF1Padding");
   String data=getPreferences(0).getString("sealed","");
   if(setup){
    cipher.init(1,store.getCertificate(ALIAS).getPublicKey());
    data=android.util.Base64.encodeToString(cipher.doFinal(token.getBytes("UTF-8")),2);
   }
   final String sealed=data;
   cipher.init(2,store.getKey(ALIAS,null));
   int s=session;
   signal=new android.os.CancellationSignal();
   android.app.AlertDialog prompt=new android.app.AlertDialog.Builder(this).setTitle("Fingerabdruck").setMessage("Finger auf den Sensor legen").setNegativeButton("Abbrechen",null).show();
   prompt.setOnDismissListener(d->signal.cancel());
   getSystemService(android.hardware.fingerprint.FingerprintManager.class).authenticate(
    new android.hardware.fingerprint.FingerprintManager.CryptoObject(cipher),signal,0,
    new android.hardware.fingerprint.FingerprintManager.AuthenticationCallback(){
     public void onAuthenticationError(int code,CharSequence error){prompt.dismiss();}
     public void onAuthenticationSucceeded(android.hardware.fingerprint.FingerprintManager.AuthenticationResult result){
      if(session!=s)return;
      try{
       String value=new String(result.getCryptoObject().getCipher().doFinal(android.util.Base64.decode(sealed,2)),"UTF-8");
       prompt.dismiss();
       if(setup){getPreferences(0).edit().putString("origin",origin).putString("sealed",sealed).apply();menu();}
       else{base=origin;token=value;LinearLayout body=page("Sitzung prüfen");call("status",new HashMap<>(),labelOn(body));}
      }catch(Exception e){prompt.dismiss();forget();login("Bitte mit Passwort anmelden.");}
     }
    },null);
  }catch(Exception e){forget();Toast.makeText(this,"Fingerabdruck nicht verfügbar.",Toast.LENGTH_LONG).show();}
 }
 TextView labelOn(LinearLayout parent){TextView info=label("",14);parent.addView(info);return info;}
 void leave(){if(account!=null)menu();else login("");}
 void legacy(String note){
  session++;uploadMode=false;selection.clear();previews=null;backupButton=null;galleryButton=null;uploadInfo=null;progress=null;viewing=false;all.clear();shown.clear();cache.evictAll();token="";query="";mode=0;
  root.removeAllViews();root.addView(label("Butchies FotoSort",26));root.addView(label("NAS verbinden",20));
  EditText address=new EditText(this);address.setSingleLine();address.setHint("Dein Servername");
  address.setText(getPreferences(0).getString("host",""));root.addView(address);
  root.addView(label("HTTPS · Port 8931 · /fotosort/",14));
  EditText key=new EditText(this);key.setHint("Freigabeschlüssel vom PC");
  key.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
  key.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);root.addView(key);
  TextView feedback=label(note,15);
  RadioGroup options=new RadioGroup(this);
  RadioButton read=new RadioButton(this),write=new RadioButton(this);
  read.setText("NAS-Galerie ansehen");write.setText("Handy-Backup und Galerie-Freigabe");
  options.addView(read);options.addView(write);read.setChecked(true);
  write.setOnCheckedChangeListener((v,on)->{key.setText("");key.setHint(on?"Upload-Schlüssel vom PC":"Freigabeschlüssel vom PC");});
  root.addView(options);
  Button loginButton=button("Verbinden",()->{
   String host=address.getText().toString().trim().replaceFirst("^https://","").replaceFirst("(:8931)?(/fotosort)?/?$","");
   String secret=key.getText().toString().trim();
   if(!host.matches("[A-Za-z0-9.-]+")||!secret.matches("[A-Za-z0-9_-]{32}")){feedback.setText("Servername und Schlüssel prüfen");return;}
   getPreferences(0).edit().putString("host",host).apply();
   base="https://"+host+":8931/fotosort/";token=secret;key.setText("");session++;
   if(write.isChecked()){feedback.setText("Verbindung prüfen …");verify(session);}else{gallery();load(0,session);}
  });
  root.addView(loginButton);
  root.addView(feedback);root.addView(label("Am PC unter Einstellungen → Verbindungen → Fernzugriff den passenden Schlüssel erzeugen. Der Schlüssel bleibt nur bis zum Abmelden im Speicher.",15));
 }
 HttpsURLConnection connection(String path,int s)throws Exception{
  String secret=token;String origin=base;
  if(s!=session)throw new IOException();
  HttpsURLConnection conn=(HttpsURLConnection)new URL(origin+path).openConnection();
  conn.setInstanceFollowRedirects(false);conn.setConnectTimeout(12000);conn.setReadTimeout(30000);conn.setUseCaches(false);
  if(!path.equals("health"))conn.setRequestProperty("Authorization","Bearer "+secret);
  return conn;
 }
 HttpsURLConnection connect(String path,int s)throws Exception{
  HttpsURLConnection conn=connection(path,s);
  int code=conn.getResponseCode();
  if(code!=200){conn.disconnect();throw new IOException(""+code);}
  return conn;
 }
 void load(int offset,int s){
  pool.execute(()->{
   try{
    if(offset==0){
     HttpsURLConnection health=connect("health",s);
     try(BufferedReader in=new BufferedReader(new InputStreamReader(health.getInputStream(),"UTF-8"))){
      if(!"FotoSort-1".equals(in.readLine()))throw new IOException();
     }finally{health.disconnect();}
    }
    HttpsURLConnection c=connect("media?offset="+offset,s);
    StringBuilder data=new StringBuilder();
    try(BufferedReader r=new BufferedReader(new InputStreamReader(c.getInputStream(),"UTF-8"))){
     String l;while((l=r.readLine())!=null){data.append(l);if(data.length()>3000000)throw new IOException();}
    }finally{c.disconnect();}
    JSONArray page=new JSONArray(data.toString());
    List<JSONObject> rows=new ArrayList<>();
    for(int i=0;i<page.length();i++)rows.add(page.getJSONObject(i));
    runOnUiThread(()->{if(session!=s)return;all.addAll(rows);filter();if(rows.size()==100)load(offset+100,s);});
   }catch(Exception e){runOnUiThread(()->{if(session!=s)return;if(account!=null){menu();Toast.makeText(this,"Galerie-Freigabe am PC prüfen.",Toast.LENGTH_LONG).show();return;}login("401".equals(e.getMessage())?"Schlüssel ungültig oder abgelaufen.":"Server, Freigabe und HTTPS-Verbindung prüfen.");});}
  });
 }
 void picture(ImageView img,String path){
  int s=session;img.setTag(path);
  Bitmap old=cache.get(path);if(old!=null){img.setImageBitmap(old);return;}
  pool.execute(()->{
   if(s!=session||!path.equals(img.getTag()))return;
   try{
    HttpsURLConnection c=connect(path,s);Bitmap b;
    try(InputStream input=c.getInputStream()){
     BitmapFactory.Options opt=new BitmapFactory.Options();
     if(path.startsWith("file")){opt.inSampleSize=2;}
     b=BitmapFactory.decodeStream(input,null,opt);
    }finally{c.disconnect();}
    if(b==null)throw new IOException();
    runOnUiThread(()->{if(session==s&&path.equals(img.getTag())){
     if(path.startsWith("thumb"))cache.put(path,b);img.setImageBitmap(b);
    }});
   }catch(Exception e){runOnUiThread(()->{if(session==s&&path.equals(img.getTag()))img.setImageResource(android.R.drawable.ic_dialog_alert);});}
  });
 }
 void gallery(){
  viewing=false;root.removeAllViews();
  LinearLayout top=new LinearLayout(this);root.addView(top);
  top.addView(label("Butchies FotoSort",21),new LinearLayout.LayoutParams(0,-2,1));top.addView(button(account==null?"Abmelden":"Zurück",()->leave()));
  EditText search=new EditText(this);search.setSingleLine();search.setHint("Name, Person, Ort oder Datum");search.setText(query);root.addView(search);
  LinearLayout filters=new LinearLayout(this);root.addView(filters);
  String[] tabs={"Alle","Fotos","Videos"};
  for(int i=0;i<3;i++){final int k=i;filters.addView(button(tabs[i],()->{mode=k;filter();}),new LinearLayout.LayoutParams(0,-2,1));}
  status=label("Lade Auswahl …",14);root.addView(status);
  grid=new GridView(this);grid.setNumColumns(GridView.AUTO_FIT);grid.setColumnWidth(dp(145));grid.setHorizontalSpacing(dp(7));grid.setVerticalSpacing(dp(7));
  root.addView(grid,new LinearLayout.LayoutParams(-1,0,1));
  adapter=new BaseAdapter(){
   public int getCount(){return shown.size();}
   public Object getItem(int i){return shown.get(i);}
   public long getItemId(int i){return shown.get(i).optLong("id");}
   public View getView(int i,View recycled,ViewGroup parent){
    JSONObject a=shown.get(i);
    LinearLayout cell=new LinearLayout(MainActivity.this);cell.setOrientation(LinearLayout.VERTICAL);
    ImageView img=new ImageView(MainActivity.this);img.setScaleType(ImageView.ScaleType.CENTER_CROP);img.setBackgroundColor(0xffedf4f5);
    cell.addView(img,-1,dp(135));picture(img,"thumb/"+a.optInt("id"));
    TextView title=label((a.optInt("video")==1?"▶ ":"")+a.optString("name"),13);title.setSingleLine();title.setEllipsize(TextUtils.TruncateAt.END);
    cell.addView(title);cell.addView(label(a.optString("city")+" "+a.optString("day"),12));return cell;
   }
  };
  grid.setAdapter(adapter);grid.setOnItemClickListener((v,item,pos,id)->open(shown.get(pos)));
  search.addTextChangedListener(new TextWatcher(){
   public void onTextChanged(CharSequence t,int a,int b,int c){query=t.toString();filter();}
   public void beforeTextChanged(CharSequence t,int a,int b,int c){}
   public void afterTextChanged(Editable e){}
  });
 }
 void filter(){
  shown.clear();String q=query.toLowerCase(Locale.GERMAN);
  for(JSONObject a:all){
   if(mode>0&&a.optInt("video")!=mode-1)continue;
   String text=a.optString("name")+" "+a.optString("people")+" "+a.optString("city")+" "+a.optString("day")+" "+a.optString("folder");
   if(text.toLowerCase(Locale.GERMAN).contains(q))shown.add(a);
  }
  status.setText(shown.size()+" Medien");adapter.notifyDataSetChanged();
 }
 void open(JSONObject a){
  viewing=true;int pos=grid.getFirstVisiblePosition();root.removeAllViews();
  root.addView(button("‹ Zurück",()->{gallery();filter();grid.setSelection(pos);}));
  String path="file/"+a.optInt("id");
  if(a.optInt("video")==1){
   VideoView v=new VideoView(this);root.addView(v,new LinearLayout.LayoutParams(-1,0,1));
   MediaController controls=new MediaController(this);v.setMediaController(controls);
   Map<String,String> headers=new HashMap<>();headers.put("Authorization","Bearer "+token);headers.put("android-allow-cross-domain-redirect","0");
   v.setVideoURI(Uri.parse(base+path),headers);v.start();
  }else{
   ImageView img=new ImageView(this);img.setScaleType(ImageView.ScaleType.FIT_CENTER);root.addView(img,new LinearLayout.LayoutParams(-1,0,1));picture(img,path);
  }
  root.addView(label(a.optString("name")+" · "+a.optString("day")+" "+a.optString("city"),16));
 }
 public void onBackPressed(){if(sending)return;if(viewing){gallery();filter();}else if(account!=null&&dashboard)moveTaskToBack(true);else if(!token.isEmpty())leave();else moveTaskToBack(true);}
 protected void onDestroy(){session++;token="";pool.shutdownNow();super.onDestroy();}
}
