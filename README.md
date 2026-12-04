# POS Security Lab

Yetki kontrolü ve eşzamanlı finans işlemleri.

![Çalışan uygulama ekranı](screenshot.jpg)

Gerçek HTTP istekleriyle giriş, oturum iptali, rol/işletme izolasyonu, satış ve iade. Ayrı rapor arayüzü eşzamanlı iade senaryosunu çalıştırır.

## Başlatma

Python 3.9+ ve standart kitaplık yeterli. Web arayüzü için terminalde aşağıdaki komutu çalıştırın ve yazdırılan loopback adresini açın.

```sh
python3 app.py
```

Analiz arayüzü `python3 web.py --port 8812` ile de açılır. “Örnek veriyi yükle” ardından “İncele” düğmesiyle baştan sona çalışır. JSON dosyası yüklenebilir; rapor JSON olarak indirilebilir veya yazdırılabilir. Web arayüzü sınırı 2 MB'dır.

## Doğrulama

```sh
python3 -m unittest discover -v
python3 demo.py
```

Bu sürümde 14 otomatik test geçti. Tarayıcıda örnek girdi, analiz ve sonuç görüntüleme akışı doğrulandı. Testler yerel ortamda çalıştırıldı; uzaktaki CI sonucu ayrıca Actions sekmesinde görülmelidir.

## Kullanım örnekleri ve sonuçlar

`python3 app.py` terminalde alpha-manager, alpha-cashier ve beta-manager için rastgele parolalar üretir. Bu hesaplarla giriş yaparak satış oluşturun. Aynı iade kimliğiyle tekrar gönderim `duplicate` döndürür. Kasiyerin iade/dışa aktarma isteği reddedilir. Başka işletmenin satışına iade yapılamaz. Yönetici audit kayıtlarını JSON olarak indirebilir.

10000 kuruş satışa iki eşzamanlı 7000 kuruş iade testinde biri kabul edilir. Karar ve kayıt `BEGIN IMMEDIATE` işlemi içinde gerçekleşir. Demo veritabanını gerçek işletme verileriyle doldurmayın.

## Güven sınırı

Demo hesaplar başlangıçta üretilir. API yalnız loopback üzerinde çalışır. TLS veya gerçek ödeme sağlayıcısı içermez. Oturumlar bellektedir; API yeniden başlatıldığında iptal olur.

## Geliştirme notu

Aralık 2026'da portföy için geliştirildi. Örnekler sentetiktir. MIT lisansı bu bağımsız çalışma koduna uygulanır.
