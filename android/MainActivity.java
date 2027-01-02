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
  Button b=new Button(this);b.setText(text);b.setAllCaps(false);b.setTextColor(0xff006f77);b.setOnClickListener(v->action.run());return b;
 }
 protected void onCreate(Bundle b){
  super.onCreate(b);
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);
  root.setBackgroundColor(Color.WHITE);root.setFitsSystemWindows(true);root.setPadding(dp(12),dp(22),dp(12),dp(16));
  setContentView(root);login("");
 }
 void login(String note){
  session++;viewing=false;all.clear();shown.clear();cache.evictAll();token="";query="";mode=0;
  root.removeAllViews();root.addView(label("Butchies FotoSort",26));root.addView(label("NAS verbinden",20));
  EditText address=new EditText(this);address.setSingleLine();address.setHint("Dein Servername");
  address.setText(getPreferences(0).getString("host",""));root.addView(address);
  root.addView(label("HTTPS · Port 8931 · /fotosort/",14));
  EditText key=new EditText(this);key.setHint("Freigabeschlüssel vom PC");
  key.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
  key.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);root.addView(key);
  TextView feedback=label(note,15);
  root.addView(button("Verbinden",()->{
   String host=address.getText().toString().trim().replaceFirst("^https://","").replaceFirst("(:8931)?(/fotosort)?/?$","");
   String secret=key.getText().toString().trim();
   if(!host.matches("[A-Za-z0-9.-]+")||!secret.matches("[A-Za-z0-9_-]{32}")){feedback.setText("Servername und Schlüssel prüfen");return;}
   getPreferences(0).edit().putString("host",host).apply();
   base="https://"+host+":8931/fotosort/";token=secret;key.setText("");gallery();load(0,session);
  }));
  root.addView(feedback);root.addView(label("Am PC unter Einstellungen → Verbindungen → Fernzugriff eine Auswahl freigeben. Der Schlüssel bleibt nur bis zum Abmelden im Speicher.",15));
 }
 HttpsURLConnection connect(String path,int s)throws Exception{
  String secret=token;String origin=base;
  if(s!=session)throw new IOException();
  HttpsURLConnection conn=(HttpsURLConnection)new URL(origin+path).openConnection();
  conn.setInstanceFollowRedirects(false);conn.setConnectTimeout(12000);conn.setReadTimeout(30000);conn.setUseCaches(false);
  if(!path.equals("health"))conn.setRequestProperty("Authorization","Bearer "+secret);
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
   }catch(Exception e){runOnUiThread(()->{if(session==s)login("401".equals(e.getMessage())?"Schlüssel ungültig oder abgelaufen.":"Server, Freigabe und HTTPS-Verbindung prüfen.");});}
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
  top.addView(label("Butchies FotoSort",21),new LinearLayout.LayoutParams(0,-2,1));top.addView(button("Abmelden",()->login("")));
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
 public void onBackPressed(){if(viewing){gallery();filter();}else if(!token.isEmpty())login("");else super.onBackPressed();}
 protected void onDestroy(){session++;token="";pool.shutdownNow();super.onDestroy();}
}
