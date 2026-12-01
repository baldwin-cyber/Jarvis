# -*- coding: utf-8 -*-
"""Dil imzasi tablosu - sifir bagimlilik, anlik dil tespiti.

Yapi:
  DILLER[lang] = (turkce_ad, ingilizce_ad, karakteristik_kelimeler, ozel_karakterler)
  SCRIPT_ARALIK = [(dil, baslangic, bitis), ...]   yazi sistemi -> dil
  SCRIPT_AYRICI  = {dil: "ozel_karakterler"}        ayni sistemdeki dilleri ayirt et

" lingua ", " langdetect ", " fasttext " gibi paketlere ihtiyac duymadan
110+ dili ayirt edebilmek icin kullanilir. Paket kurulumu yok, model dosyasi
yok, CPU maliyeti ~0.
"""
from typing import Dict, List, Tuple

DILLER: Dict[str, Tuple[str, str, str, str]] = {
    "tr": ("Turkce", "Turkish", "bir bu da de ile icin gibi ama cok daha en az ne var yok nasil neden hangi simdi sonra once ben sen biz siz onlar degil mi yaz calistir olustur duzenle dosya klasor kod hata merhaba selam lutfen yardim nasilsin dosyalari programi kodu sil ekle degistir yapabilir eder misin yazabilir mi acaba nasil calistirilir bana sana bize size benim senin bizim sizin onun tesekkurler sagol kendini tanit seviyorum sevmek napaliyorsun uzere buyrun kahve tarifi yemek mutlu uzgun yoruldum memnun tamam oldu olur olmaz bitti devam emin aslinda yani tabii istiyorum basla dur kapat kaydet ekran resim video ses muzik kitap oyun film sifre hesap parola sorun uyari yavas hizli pil enerji bilgisayar telefon internet laptop masaustu yazilim programlama calisma testi deneme kardes anne baba cocuk aile arkadas guzel kotu buyuk kucuk yeni eski dogru yanlis burada orada dunden yarin gunler hafta yil saat dakika ziyaret gezi icmek uyku yorgun mutluluk sey isi ayni farkli baska boyle seyle kim nerede kac calismak calisiyor calismiyor baglandi yuklendi guncelleme kurulum kopyala yapistir goster bul bulun anlat ogren dinle bak git gel yap yapmak yapabilirsin yapabilir edebilir edebilirsin iste istek beceri yetenek ozellik ayar ayarlar teyit onay onayla geri dosyam dosyani klasoru ayarla acilan ekleme cikarma olusturma yazma okuma calistirma sorgu cevap soru sohbet mesaj mesaji konusma cevir ceviri cevirisi dil diller turkce ingilizce arayuz verir verirsin verelim veriyor vermiyor verin versen hayir evet belki kesinlikle fazla yeterli gerek lazim cok fazla su orada birkac hepsi hicbiri hersey", "cgiIIosuuCGIOSUaiî"),
    "en": ("English", "English", "the and is are was were of to in for with that this you your it not but have has had what how why when where which can will would should could there their about", "theand"),
    "de": ("Almanca", "German", "der die das und ist sind war waren ein eine zu in fur mit auf von nicht sich auch als dass wird werden hier ich du er sie wir ihr mir mich dich uns euch man mehr sehr gut schlecht gross klein neu alt heute morgen gestern jetzt dann wann warum wie was wo wer bitte danke hallo tschuss lesen schreiben datei ordner programm fenster computer bild video musik spiel machen sagen antworten zeit tag nacht jahr woche monat haus stadt land menschen frau mann kind familie freund arbeit wasser kaffee tee essen trinken schlafen gehen kommen sehen finden denken wissen geben nehmen kaufen", "ß"),
    "fr": ("Fransizca", "French", "le la les et est sont un une des de du a en pour avec que qui ne pas plus dans sur par ce cette il elle nous vous je tu ils elles mon ton son notre votre leur mais donc car tres bien mal grand petit nouveau vieux aujourd hui demain hier maintenant quand pourquoi comment quoi ou merci bonjour salut au revoir lire ecrire fichier dossier programme fenetre image musique jeu faire dire reponse temps jour nuit annee mois maison ville pays personne femme homme enfant famille ami travail eau cafe the manger dormir aller venir voir trouver penser savoir donner prendre acheter", "çèêàûôœ"),
    "es": ("Ispanyolca", "Spanish", "el la los las y es son un una unos de del al en por con para que no se lo su mas como pero mi tu yo ella nosotros ellos ellas mio tuyo nuestro vuestro me te nos os quiero quiere puede puedes hay tiene tengo hace hacer leer escribir archivo carpeta programa ventana imagen musica juego decir responder tiempo dia noche ano semana mes casa ciudad pais persona mujer hombre nino familia amigo trabajo agua cafe comida beber dormir salir volver ver encontrar pensar saber dar tomar comprar hola adios gracias por favor muy bien mal nuevo viejo hoy manana ayer ahora cuando porque donde quien cual", "ñ¿¡"),
    "it": ("Italyanca", "Italian", "il lo la gli le e sono un una di del della in per con che non si ma piu come anche da questo ciao puoi scrivere programma grazie mille me stai aiuto aiutami io lui lei noi voi loro mio tuo suo nostro vostro ma quindi perche come quando dove chi molto bene male grande piccolo nuovo vecchio oggi domani ieri adesso fa fare dire rispondere tempo giorno notte anno mese settimana casa citta paese persona donna uomo bambino famiglia amico lavoro acqua caffe cibo bere dormire uscire tornare vedere trovare pensare sapere dare prendere comprare prego leggere file cartella finestra immagine musica gioco sto sta", "àèéìòù"),
    "pt": ("Portekizce", "Portuguese", "o a os as e sao um uma do da dos das em no na para com que nao se mais como tambem por voce eu ele ela nos voces meu teu seu nosso vosso mas portanto porque como quando onde quem muito bem mal grande pequeno novo velho hoje amanha ontem agora fazer dizer responder tempo dia noite ano semana mes casa cidade pais pessoa mulher homem crianca familia amigo trabalho agua cafe comida beber dormir sair voltar ver encontrar pensar saber dar tomar comprar ola adeus obrigado por favor ler escrever arquivo pasta programa janela imagem musica jogo", "ãõçê"),
    "nl": ("Felemenkce", "Dutch", "de het een en is zijn was waren van in voor met op te dat die niet aan als maar ook er ik je hij we jullie mijn jouw haar onze hun maar daarom want heel goed slecht groot klein nieuw oud vandaag morgen gisteren nu wanneer waarom hoe wat wie graag bedankt hallo dag lezen schrijven bestand map programma venster beeld muziek spel doen zeggen antwoord tijd dag nacht jaar maand week huis stad land persoon vrouw man kind familie vriend werk water koffie thee eten drinken slapen gaan komen zien vinden denken weten geven nemen kopen", "ij"),
    "pl": ("Lehce", "Polish", "i w z na nie do to sie ze jest sa jak ale po za od dla przez tym tylko juz czy przy zeby ktory on ona my wy co ten ta te tego tej tamten wszystko nic bardzo dobrze zle duzy maly nowy stary dzisiaj jutro wczoraj teraz kiedy dlaczego gdzie kto prosze dziekuje czesc zarecznie czytaj pisz plik folder program okno obraz muzyka gra robic mowic odpowiedz czas dzien noc rok miesiac tydzien dom miasto kraj czlowiek kobieta mezczyzna dziecko rodzina kolega praca woda kawa jedz pic spac wyjsc wracac widziec znajc myslec wiedziec dac wziac kupic", "ąęłżźćńś"),
    "sv": ("Isvece", "Swedish", "och det att i en jag hon som han pa for med av den till inte om har men vi kan du han hon hej vädret mycket snällt dag glad tack hjälp vad hur varför när vem läs skriv fil mapp program fönster bild musik spel göra säga svara tid natt år månad vecka hus stad land person kvinna man barn familj vän arbete vatten kaffe te äta drikka sova gå kom se hitta tänka veta ge ta köpa stor liten ny gammel idag imorgon igår nu ja nej mer mindre alla inget något", "åäö"),
    "da": ("Dancaca", "Danish", "og det at en den til er som pa de med af for ikke der var men jeg han hun vi du hej vejret meget smukt dag glad tak hjælp hvad hvordan hvorfor hvornår hvem læs skriv fil mappe program vindue billede musik spil gør sig tage svar tid nat år måned uge hus by land person kvinde mand barn familie ven arbejde vand kaffe te spise drikke sove gå kom se finde tænke vide give tage købe stor lille ny gammel i dag imorgen i går nu ja nej mere alle intet noget", "æøå"),
    "no": ("Norveçce", "Norwegian", "og det er en til pa av for med som ikke men har om sa var jeg kan han hun vi du hei vaeret veldig bra dag glad takk hjelp hva hvordan hvorfor naar hvem les skriv fil mappe program vindu bilde musik spill gjore si svar tid natt aar maaned uke hus by land person kvinne mann barn familie venn arbeid vann kaffe te spise drikke sove ga kom se finne tenke vite gi ta kjope stor liten ny gammel i dag i morgen i gaaar naa ja nei mer mindre alle ingenting noe", "æøå"),
    "fi": ("Fincede", "Finnish", "ja on ei se etta ne joka joku mutta niin kun kuin myos vain siita han mina me te kuuluu kirjoita ohjelma tiedostoon mita onko hei sinua tarvitsen tana nyt huomenna eilen kauni hyva ilma sataa ulos sisalla koti tyot kahvi ruoka juoda nukkua lukea ladata kansio kuva musiikki peli vastata aika vuosi kuukausi viikko maa kaupunki ihminen nainen mies lapsi perhe tyo vesi paahto syoda nukua menna tulla nähdä löytää ajatella tietää antaa ottaa ostaa suuri pieni uusi vanha", "äö"),
    "cs": ("Cekce", "Czech", "a v se je na ze to ale jako pro za nebo jen ktery byt jsou byl ma jeho dobry den muzes prosim napisat program mujete chci potrebuji dnes venku pocas he s tebou krasny hezky rano vecer v noci dom zeme mesto svet clovek zena muz dete rodina prace voda kava jidlo pit spat venjit jit cist psat soubor slozka okno obraz hudba hra rict cas odpoved rok mesic tyden stul stole stilet", "ěščřžýáíé"),
    "sk": ("Slovakce", "Slovak", "a v sa je na ze to ale ako pre za alebo len ktory byt su bol ma jeho kto", "ľĺŕščžýáíé"),
    "hu": ("Macarca", "Hungarian", "a az es egy hogy nem is de van meg csak meg mar ez az nem kell lehet vagy most jo vagyon nagyon konyen reggel este ejjel nappal hazam kint utca szoba konyha asztal szek olvasni irni fajl mappa program ablak kep zene jate csinal mond valasz ido ev honap het barat csalad munka viz kaffe etel inni alni venni nagy kicsi uj regi", "őűáéíöúü"),
    "ro": ("Rumence", "Romanian", "si sau de la in cu pe un o care este nu pentru din mai ca dar sa acest aceasta aceeasi ce cine unde cand cum zi noapte an luna saptamana casa oras tara om femeie copil familie munca apa cafea mancare baut somn iesi citi scrie fisier dosar program fereastra imagine muzica joc raspunde timp mare mic nou vechi acum da nu mult putin toate nimic ceva", "ăâîșț"),
    "hr": ("Hirvatce", "Croatian", "i je na se za su da od kao ali ili ne sto kada moze biti ovaj ovdje", "čćžšđ"),
    "sr": ("Sırpca", "Serbian", "i je na se za su da od kao ili ne sto kada moze biti ovaj ovde danas vreme lepo zelim napolju citaj fajl objasni sta radi hvala molim te rad voda kafa hrana spavanje vreme godina mesec nedelja jutro vecer noc covek zena decak porodica posao grad drzava program prozor slika muzika igra odgovor veliki mali nov star sada da ne sve nista nesto", "чћжшђ"),
    "sl": ("Slovence", "Slovenian", "in je na se za so da od kot ali ne kaj ko lahko biti ta", "čšž"),
    "bs": ("Bosnaca", "Bosnian", "i je na se za su da od kao ili ne sta kada moze biti ovaj", "ćžšđ"),
    "et": ("Estonca", "Estonian", "ja on ei see et ka mis aga kui voi oma oli kuid uks veel juba kas", "õäöü"),
    "lv": ("Letonce", "Latvian", "un ir ka par no bet tas kas vai jau tikai tad ari sis vins", "āčēģīķļņū"),
    "lt": ("Litvanyaca", "Lithuanian", "ir yra su be is apie tai kas arba tik jau sis jis ji mes jus", "ąčęėįšųūž"),
    "sq": ("Arnavutca", "Albanian", "dhe ne per te me nga si por eshte jane ky kjo jo shume ate", "çë"),
    "mk": ("Makedonca", "Macedonian", "i vo na za se da od so no ne sto koga moze bide ovoj toa denes vreme e ubavo sakaam nadvor citaj fajl objasni sto radi blagodaram molim te rabota voda kafa hrana spanie vreme godina mesec nedelja utrovo vecer noc covek zena dete porodica posla grad drzava program prozor slika muzika igra odgovor golem mal nov star sega da ne site nisto nisto", "ѓќљњџ"),
    "tl": ("Tagalogca", "Tagalog", "ang ng sa na at ay mga ko may hindi ito ka para pero naman", "ng"),
    "id": ("Endonezce", "Indonesian", "yang dan di ke dari untuk dengan pada ini itu adalah tidak akan bisa saya kita", "yang"),
    "ms": ("Malayca", "Malay", "yang dan di ke dari untuk dengan pada ini itu adalah tidak akan boleh saya kita kami", "yang"),
    "sw": ("Svahili", "Swahili", "na ya kwa ni katika kuwa hii hiyo huyo wale mimi wewe yeye hao kama lakini", "kw"),
    "af": ("Afrikaans", "Afrikaans", "die en van in is nie met wat hy sy hulle ons julle om te maar sal", "vir"),
    "ca": ("Katalanca", "Catalan", "el la els les i es son un una de del al en per amb que no mes pero aquest", "a·l"),
    "eu": ("Baskça", "Basque", "eta edo baina bat batzuk du dute duzu hau haiek hori zer gero non nor", "ñ"),
    "gl": ("Galceca", "Galician", "o a os as e son un unha do da dos das en no na para con que non se mais", "ñ"),
    "vi": ("Vietnamca", "Vietnamese", "va cua la co khong duoc trong cho nhung nguoi nay do khi da voi", "ơưđạảấầẩẫậắằẳẵặ"),
    "so": ("Somali", "Somali", "iyo oo ka ku la in uu ah waa waxa waxaa sida laakiin haddii", "ay"),
    "ha": ("Hausa", "Hausa", "da na ta a ya ba ne ce ko kuma amma wannan wadannan mu wata", "yƙ"),
    "yo": ("Yoruba", "Yoruba", "ati ni si ti wa won o pe naa yii yoo kan kini", "yƙ"),
    "ig": ("Igbo", "Igbo", "na ya ka mere nke gi nwere anyi unu ha ma gi", "ị"),
    "zu": ("Zulu", "Zulu", "futhi noma ukuthi kodwa ngoba uma ngu lo leli leyo laba", "yƙ"),
    "xh": ("Xhosa", "Xhosa", "kwaye nge into okanye ngoba kodwa ukuba le lo aba", "yƙ"),
    "st": ("Sesotho", "Sesotho", "le ho ka ea ba se bo sa empa ha", "hũ"),
    "mt": ("Malta", "Maltese", "u il li ma fl ta hu dan biex kien hu hi meta min", "ħŧ"),
    "ga": ("Irlanda", "Irish", "agus an is le do ar go ni nach bhi ta seo sin", "áéíóú"),
    "cy": ("Galler", "Welsh", "y yr a i yn o ar gyda hi mae ond hyn hon achos", "ŵŷ"),
    "is": ("Izlandaca", "Icelandic", "og ad i er var ekki um thad this their hun hann", "þæðöáí"),
    "la": ("Latince", "Latin", "et in ad non ut est sunt qui sed de ex hoc haec", "aeiouk"),
    "eo": ("Esperanto", "Esperanto", "kaj la de al estas ne por kun sed pri tio tiu these esti", "ĝĥĵŝŭ"),
    "jv": ("Cawaca", "Javanese", "lan karo ing saka kanggo iki ora uga kang anya", "ng"),
    "su": ("Sundanese", "Sundanese", "jeung anu ka di ti aya nu ku nya", "ng"),
    "ceb": ("Cebuano", "Cebuano", "ug ang mga nga sa ka ni si kang kini kana adunay", "ng"),
    "mai": ("Maithili", "Maithili", "ra ki hau se ta nhi nga lai kah bang ahi", "ai"),
    "kok": ("Konkani", "Konkani", "ani ki tev se kasa re ai tu", "ai"),
    "mni": ("Manipuri", "Manipuri", "a charen nge ka lai o", "ai"),
    "bho": ("Bhojpuri", "Bhojpuri", "ka ke bhi nhi baad khade lage", "ai"),
    "twi": ("Twi", "Twi", "na no ne ye ara yen ko won nyanso", "yƙ"),
    "men": ("Mende", "Mende", "a e i u o ka te ke kpe", "yƙ"),
    "nso": ("Nsobe", "Nsobe", "a e i ke o va ba n", "yƙ"),
    "fon": ("Fon", "Fon", "a e do me de ko na", "yƙ"),
    "kik": ("Kikuyu", "Kikuyu", "na wa ni ka nchi u", "yƙ"),
    "lua": ("Luba-Katanga", "Luba-Katanga", "a e i o u ka ndala", "yƙ"),
    "bem": ("Bemba", "Bemba", "a e i o u ka wa", "yƙ"),
    "ewe": ("Ewe", "Ewe", "a e do me de ko na ye", "yƙ"),
    "ak": ("Akan", "Akan", "a e i o u wa ka", "yƙ"),
    "ss": ("Swati", "Swati", "a e i o u ka na", "yƙ"),
    "ts": ("Tsonga", "Tsonga", "a e i o u ka na", "yƙ"),
    "ve": ("Venda", "Venda", "a e i o u ka na", "yƙ"),
    "nr": ("Ndebele", "Ndebele", "a e i o u ka na", "yƙ"),
    "sn": ("Shona", "Shona", "a e i o u ka na", "yƙ"),
    "nbl": ("Ndebele (IsiNdebele)", "Ndebele (IsiNdebele)", "a e i o u ka na", "yƙ"),
    "nde": ("Ndau", "Ndau", "a e i o u ka na", "yƙ"),
    "ak2": ("Fante", "Fante", "a e i o u wa ka", "yƙ"),
    "ber": ("Berberce", "Berber", "a d u i w akken yiwen ila", "aƙ"),
    "zgh": ("Tamazight", "Standard Moroccan Tamazight", "a d u i w akken yiwen ila", "aƙ"),
    "tzm": ("Tamazight (Merkez)", "Central Atlas Tamazight", "a d u i w akken yiwen ila", "aƙ"),
    "shi": ("Tachelhit", "Tachelhit", "a d u i w akken yiwen ila", "aƙ"),
    "sgn": ("Isaret dilleri", "Sign Languages", "", "sign"),
}

DILLER.update({
    "ar": ("Arapca", "Arabic", "في من على أن إلى عن مع هذا هذه الذي كان لا ما", ""),
    "fa": ("Farsca", "Persian", "و در با این آن یک که برای است از تا هم می های کرد شده بود نیز دارد کنید خوب هست همه زیرا", "پچژگیک"),
    "ur": ("Urduca", "Urdu", "اور ہے کے کی کا میں سے ہو گیا نہیں", "ٹڈڑںے"),
    "ps": ("Pestuca", "Pashto", "او په د لپاره چې دا ده دی", "ټډړږ"),
    "sd": ("Sinca", "Sindhi", "جو جي کان لاءِ هو", ""),
    "ug": ("Uygurca", "Uyghur", "بۇ ئۇن ئۈچۈن شۇ بولۇپ", ""),
    "ckb": ("Soranca", "Kurdish (Sorani)", "و ل بۆ ئەم بێ لە کە", "پچژگ"),
    "ku": ("Kurmanduca", "Kurdish (Kurmanji)", "û ji li di bi bo ew ez", "çğ"),
    "bal": ("Baluccuca", "Baluchi", "و نہ کہ اے یا بہ", "پچژگ"),
    "skr": ("Saraikce", "Saraiki", "جو جي کان", ""),
    "he": ("Ibranice", "Hebrew", "של את על לא זה הוא עם כי יש", "ױײ״"),
    "yi": ("Yidce", "Yiddish", "און אַ אַן איז דער צו", "ױײ״"),
    "ru": ("Rusca", "Russian", "и в не на что он с как а то все она так его но да ты к у же вы за бы по только ее мне было вот от меня еще нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь опять уж вам ведь там потом себя ничего ей может они тут где есть надо ней для мы тебя их чем была сам чтоб без будто чего раз тоже себе под будет ж тогда кто этот того потому этого какой совсем ним здесь этом один почти мой тем чтобы нее сейчас были куда зачем всех никогда можно при наконец два об другой хоть после над больше тот через эти нас про всего них какая много разве три эту моя впрочем хорошо свою этой перед иногда лучше чуть том нельзя такой им более всегда конечно всю между", "ыэъьё"),
    "uk": ("Ukraynaca", "Ukrainian", "і в не на що він з як а то все вона так його але ти до у же ви за би по тільки її мені було від мене ще немає про зараз коли навіть ну раптом ці вже або ні бути був вас нейбудзь зноў вам там потім себе нічого їй може вони тут де є треба ми тебе їх чим була сам щоб без чого раз теж собі під буде ж тоді хто цей того таму цього який зовсім ім цьому один амаль мій тим неї були куди навіщо всіх ніколи можна при нарешті два інший хоць після над більше той праз ці нас всього яка багато всю між сьогодні дуже гарна погода вулицю читати файл пояснити що робить дякую ласка піти вийти дому роботи вода кава їжа спати час рік місяць тиждень ранок вечір ніч люди жінка чоловік дитина родина комп'ютер програма вікно зображення музика гра відповідь великий малий новий старий зараз так ні все", "їєґі"),
    "bg": ("Bulgarca", "Bulgarian", "на в с да се за от по като не но той тя то дали са който или ще ли го аз ти ние вие днес е много хубаво искам да изляза навън времето облаци вятър дъжд сняг слънце здраве благодаря моля прочети файла обясни какво прави вкъщи работа хляб вода кафе яде пие спи час година месец седмица сутрин вечер нощ човек жена мъж дете семейство град страна програма прозорец картина музика игра отговор голям малък нов стар сега да не всичко нищо нещо", "ъщ"),
    "be": ("Belarusca", "Belarusian", "і ў не на што ён з як а то ўсё яна так яго але ты да ўж вы за бы па толькі яе мне было ад мяне яшчэ няма пра зараз калі нават ну раптом ці ужо або ні быць быў да вас зноў вам там потым сябе нічого ёй можа яны тут дзе ёсць трэба мы цябе іх чым была сам каб без чаго раз сабе пад будзе ж тады хто гэты таго таму гэтага які зусім тут адзін мой тым яе былі куди навошта ўсіх ніколі можна пры нарэшце два іншы хоць пасля над большой праз гэты нас ўсяго якая шмат разве тры гэту мая добра сваё гэтай перад лепш толькі там нельга такі больш заўсёды вядома ўсю паміж сёння вельмі прыгожа надвор'е паветра хочу выйсці чытаць файл тлумачыць што робіць дзякуй калі ласка праца вада кава ежа спаць час год месяц тыдзень ранік вечар ноч чалавек жанчына дзеці сям'я праграма акно выява музыка гульня адказ вялікі малы новы стары цяпер так не ўсё нічога нешта", "ўі"),
    "kk": ("Kazakca", "Kazakh", "және бұл ол бір үшін мен де не бар көп жоқ қалай сонда да", "ӘҰ"),
    "ky": ("Kırgızca", "Kyrgyz", "жана бул ал бир үчүн мен эمне жок кандай ошондо да де", "ӨӰ"),
    "tg": ("Tacikca", "Tajik", "ва дар аз ин он ба бо ки аммо на ҳамо як ин ки ту аст буд мешавад", "ӯқӣ"),
    "tt": ("Tatarca", "Tatar", "һәм бу шул ул бер өчен мин ни юк ничек шунда да ди", "ӧҮ"),
    "mn": ("Moğolca", "Mongolian", "ба бөгөд энэ тэр нэг учир би чи биш байна хэрэв", "ӨҰ"),
    "os": ("Ossetian", "Ossetian", "æмæ та æу æй а бæстæй нæ уылдзар", "ӕӈ"),
    "ab": ("Abhazca", "Abkhaz", "амшъа аиба ара ажәа уибашъу увыпшъа", "ӕӈ"),
    "ka": ("Gurca", "Georgian", "და ეს ის ერთი ჩენი შენი მაგრამ ან რა როგორ სად როდის", "ქრ"),
    "hy": ("Ermenice", "Armenian", "և սա այդ մեկ ես դու նա բայց կամ ինչ ինչպես երբ որտեղ", "ՓՖ"),
    "el": ("Yunanca", "Greek", "και το της των στο για με από που δεν είναι να ο η θα", "ΆΈΪΫ"),
    "grc": ("Eski Yunanca", "Ancient Greek", "καὶ τὸ τῆς τῶν ἐν μὲ ἀπὸ ὅτι οὐκ ἔστιν", "ΆΈΪΫ"),
    "zh": ("Mandarin", "Chinese (Simplified)", "的 了 在 是 我 有 和 就 不 人 都 一 一个 上 也 很 到 说 要 去 你 会 着 没有 看 好 自己 这", "的這了嗎呢"),
    "zh-TW": ("Mandarin", "Chinese (Traditional)", "的 了 在 是 我 有 和 就 不 人 都 一 一個 上 也 很 到 說 要 去 你 會 著 沒 看 好 自己 這", "的這了嗎呢"),
    "yue": ("Kantonca", "Cantonese", "嘅 係 我 唔 喺 同 冇 呢 個 咗 啲 嘢", "嘅係喺咗啲"),
    "ja": ("Japonca", "Japanese", "の に は を た が で て と し れ さ ある いる も する から な こと として い や れる など ない この ため その あっ よう また もの という あり まで られ なる へ か だ これ によって により おり より による ず なり られる において ば なかっ なく しかし について せ だっ その後 できる それ う ので なお のみ でき き つ における および いう さらに でも ら たり その他 に関する たち ます ん なら に対して 特に せる 及び これら とき では にて ほか ながら うち そして とともに ただし かつて それぞれ または に対する ほとんど と共に といった です とも ところ ここ", "のにして"),
    "ko": ("Korece", "Korean", "이 그 저 것 수 등 및 에서 있고 하다 없다 되다 하는 있다 이다 그리고 하지만 그런데 그래서 때문", "힣"),
    "th": ("Tayca", "Thai", "และ ที่ ของ ใน ไม่ เป็น ได้ จะ มี ให้ ไป มา กับ เมื่อ แต่ หรือ", "ะั"),
    "lo": ("Lao", "Lao", "ແລະ ໃນ ຂອງ ບໍ່ ເປັນ ຈະ ມີ ໄດ້ ຫຼື", "ັ"),
    "my": ("Burmaca", "Burmese", "နှင့် ဒီ သူ ကို မဟုတ် ရန် နဲ့ တွင် က များ", "ေ"),
    "km": ("Kmerce", "Khmer", "និង នេះ គឺ ក្នុង មិន ទៅ មាន តែ", "ាំ"),
    "bo": ("Tibetce", "Tibetan", "དང་ འདི་ མེད་ ཀྱི་ ཡིན་ ཞིག", "ིུྃ"),
    "dz": ("Dzongkha", "Dzongkha", "དང་ འདི་ མེད་ ཀྱི་ ཡིན་ ཞིག", "ིུྃ"),
    "hi": ("Hintce", "Hindi", "और यह वह एक में है कि नहीं से को भी होता कर लिए बहुत क्या जो सकता हम आप", "ाईू"),
    "mr": ("Maratice", "Marathi", "आणि हे ते एक मध्ये आहे की नाही पण तो ती मी तू आम्ही", "ाईू"),
    "ne": ("Nepalce", "Nepali", "र यो त्यो एक छ मा छ छन् तर म न तपाईं हामी", "ाईू"),
    "sa": ("Sanskritce", "Sanskrit", "च वा तु एव हि अहम् त्वम् यत् किम् न अस्ति", "ाईू"),
    "bn": ("Bengalce", "Bengali", "এবং এই সেই একটি না তে যে করা হয় আমি তুমি আপনি", "াঈূ"),
    "as": ("Assamce", "Assamese", "আৰু এই সেই এটা নহয় কৰা মই তুমি আপুনি", "াঈূ"),
    "gu": ("Gujarati", "Gujarati", "અને આ તે એક છે નહીં કરી હું તું અમે", "ાઈૂ"),
    "pa": ("Pencabce", "Punjabi", "ਅਤੇ ਇਹ ਉਹ ਇੱਕ ਹੈ ਨਹੀਂ ਕੀਤਾ ਮੈਂ ਤੁਸੀਂ ਅਸੀਂ", "ਾਈੂ"),
    "si": ("Sinhalce", "Sinhala", "සහ මේ ඒ එක නැත කර මම ඔබ අප", "ාඑු"),
    "ta": ("Tamilce", "Tamil", "மற்றும் இந்த அந்த ஒரு என்று உள்ள நான் நீங்கள் அவர்", "ாஎு"),
    "te": ("Teluguc", "Telugu", "మరియు ఈ ఆ ఒక కు లో నుండి నేను మీరు", "ాఎు"),
    "ml": ("Malayalamce", "Malayalam", "ഒരു ആണ് ഇത് അത് എന്ന് ഞാൻ നീ", "ാഎു"),
    "kn": ("Kannadce", "Kannada", "ಮತ್ತು ಈ ಆ ಒಂದು ಇಲ್ಲ ನಾನು ನೀವು", "ಾಎು"),
    "or": ("Odice", "Odia", "ଏବଂ ଏହି ସେ ଗୋଟିଏ ନାହିଁ ମୁଁ ତୁମେ", "ାଏୁ"),
    "dv": ("Dhivehi", "Dhivehi", "އަކު މިމި އެއް ނު މާއި ޔައި", "ހްޖެހި"),
    "syc": ("Suryanca", "Syriac", "ܘܠܐ ܗܐ ܐܝܠܐ ܕܝܢ", "ܐܝܠܐ"),
    "arc": ("Aramice", "Aramaic", "ܘܠܐ ܗܐ ܐܝܠܐ ܕܝܢ", "ܐܝܠܐ"),
    "am": ("Amharca", "Amharic", "እና ይህ አይደለም በላይ እንደ", "አይ"),
    "ti": ("Tigrinya", "Tigrinya", "እና ይህ አይደለም በላይ እንደ", "አይ"),
    "tiw": ("Tiwi", "Tiwi", "kaa e ti nga yirringu", "yƙ"),
    "yav": ("Yorubaca", "Yoruba (Yaruba)", "ati ni si ti wa won o pe naa yii yoo kan kini", "yƙ"),
    "chr": ("Ceronoki", "Cherokee", "ᎠᎯᎩ ᏩᏴ ᎢᏏᏓ ᎾᏓᏆ ᏧᏓ Ꮳ", "ᏣᎳᎩ"),
    "iku": ("Inuktitut", "Inuktitut", "ka ᐊᒃᓴᒃᖅ ᓂᕐᖅ ᖃᕐᓇ ᐅᕐᒃ", "ᐃᑦᓇᑦ"),
    "oji": ("Ojibwe", "Ojibwe", "ᐊᓂ ᓂᕐᖅ ᐊᒃᓴᒃ ᖃᕐᓇ ᐅᕐᒃ", "ᐃᑦᓇᑦ"),
    "crj": ("Kri", "Cree", "ᐊᐃ ᓂᕐᖅ ᐊᒃᓴᒃ ᖃᕐᓇ ᐅᕐᒃ", "ᐃᑦᓇᑦ"),
    "nsk": ("Naskapi", "Naskapi", "ᐊᐃ ᓂᕐᖅ ᐊᒃᓴᒃ ᖃᕐᓇ ᐅᕐᒃ", "ᐃᑦᓇᑦ"),
    "vai": ("Vayca", "Vai", "ꕉꔤ ꕉ꒒ ꕉꓐ ꕉꔒ ꕉꕜ", "ꕉꔤ"),
    "mh": ("Marshalce", "Marshallese", "añ kōnij ko rejtoñ", "añ"),
    "chm": ("Marice", "Mari", "а ме кӓ дӓмӓшӧ лӓ", "ӧ"),
    "ce": ("Cecence", "Chechen", "а ме на хӑо си ва", "ӧ"),
    "cv": ("Cuvasc", "Chuvash", "та те эпир кам ăна пулнă", "ӑӗ"),
    "sah": ("Yakutce", "Sakha", "та те эмиэ хайа сирэ", "ӧ"),
    "koi": ("Komic", "Komi", "а кӧ ӧтӧн сӧдӧн", "ӧ"),
    "mhr": ("Marice (Meadow)", "Mari (Meadow)", "а кӧ дӓмӓшӧ лӓ", "ӧ"),
    "krc": ("Karaimce", "Karaim", "а кӧ та анчах нӧс", "ӧ"),
    "tyv": ("Tuvinyaca", "Tuvinian", "а кӧ дыны ӧт", "ӧ"),
    "se": ("Kuzey Sami", "Northern Sami", "ja dat lei guo ođđo dál á ái", "áŋ"),
    "smi": ("Sami", "Sami", "ja dat lei guo ođđo dál á ái", "áŋ"),
    "nan": ("Min Nan", "Min Nan", "kap si lah kāu ūi", "ê"),
    "wuu": ("Wu", "Wu", "de di le ge a bu yi", "的"),
    "hak": ("Hakka", "Hakka", "de di le ge a bu yi", "的"),
    "jbo": ("Lojban", "Lojban", "mi do ti o ganu lo jbobau", "aeiou"),
    "sgn": ("Isaret dilleri", "Sign Languages", "", "sign"),
})

# Yazi sistemi -> dil eslesmesi (karakter araligi).
# Guclu sinyal: metnin belirgin kismi tek bir yazi sistemindeyse o dildir.
SCRIPT_ARALIK: List[Tuple[str, int, int]] = [
    ("ar", 0x600, 0x6FF),
    ("ar", 0x750, 0x77F),
    ("ar", 0x8A0, 0x8FF),
    ("ar", 0xFB50, 0xFDFF),
    ("ar", 0xFE70, 0xFEFF),
    ("he", 0x590, 0x5FF),
    ("he", 0xFB1D, 0xFB4F),
    ("ru", 0x400, 0x4FF),
    ("ru", 0x500, 0x52F),
    ("el", 0x370, 0x3FF),
    ("el", 0x1F00, 0x1FFF),
    ("ka", 0x10A0, 0x10FF),
    ("ka", 0x1C90, 0x1CBF),
    ("ka", 0x2D00, 0x2D2F),
    ("hy", 0x530, 0x58F),
    ("hy", 0xFB13, 0xFB17),
    ("zh", 0x4E00, 0x9FFF),
    ("zh", 0x3400, 0x4DBF),
    ("zh", 0xF900, 0xFAFF),
    ("zh", 0x3000, 0x303F),
    ("ja", 0x3040, 0x309F),
    ("ja", 0x30A0, 0x30FF),
    ("ko", 0xAC00, 0xD7AF),
    ("ko", 0x1100, 0x11FF),
    ("ko", 0x3130, 0x318F),
    ("th", 0xE00, 0xE7F),
    ("lo", 0xE80, 0xEFF),
    ("my", 0x1000, 0x109F),
    ("my", 0xA9E0, 0xA9FF),
    ("my", 0xAA60, 0xAA7F),
    ("km", 0x1780, 0x17FF),
    ("km", 0x19E0, 0x19FF),
    ("bo", 0xF00, 0xFFF),
    ("dz", 0xF00, 0xFFF),
    ("hi", 0x900, 0x97F),
    ("bn", 0x980, 0x9FF),
    ("gu", 0xA80, 0xAFF),
    ("pa", 0xA00, 0xA7F),
    ("or", 0xB00, 0xB7F),
    ("ta", 0xB80, 0xBFF),
    ("te", 0xC00, 0xC7F),
    ("kn", 0xC80, 0xCFF),
    ("ml", 0xD00, 0xD7F),
    ("si", 0xD80, 0xDFF),
    ("dv", 0x780, 0x7BF),
    ("syc", 0x700, 0x74F),
    ("chr", 0x13A0, 0x13FF),
    ("vai", 0xA500, 0xA63F),
    ("tiw", 0x1E900, 0x1E95F),
    ("sgn", 0x1F900, 0x1F9FF),
    ("am", 0x1200, 0x137F),
    ("am", 0x1380, 0x139F),
]

# Ayni yazi sistemini paylasan diller icin ayirt edici karakterler.
SCRIPT_AYRICI: Dict[str, str] = {
    "fa": "پچژگیک",   # Farsca (y=U+06CC, k=U+06A9)
    "ar": "يىة",   # Arapca (y=U+064A)
    "ur": "ٹڈڑںے",   # Urduca
    "ps": "ټډړږ",   # Pestuca
    "ru": "ыэъё",   # Rusca
    "uk": "їєґі",   # Ukraynaca
    "bg": "ъщ",   # Bulgarca
    "kk": "ӘҰ",   # Kazakca
    "sr": "ђћџ",   # Sırpca
    "el": "ςΆΈΪΫ",   # Yunanca
    "ka": "ქღყშ",   # Gurca
    "hy": "ՓՖ",   # Ermenice
    "zh": "的這嗎呢",   # Mandarin
    "ja": "のにして",   # Japonca
    "ko": "힣",   # Korece
    "th": "ะั",   # Tayca
    "hi": "ाईू",   # Hintce
    "bn": "াঈূ",   # Bengalce
    "ta": "ாஎு",   # Tamilce
    "ml": "ാഎു",   # Malayalamce
    "he": "ױײ״",   # Ibranice
    "am": "አይ",   # Amharca
    "te": "ాఎు",   # Teluguc
    "kn": "ಾಎು",   # Kannadce
    "gu": "ાઈૂ",   # Gujarati
    "pa": "ਾਈੂ",   # Pencabce
    "or": "ାଏୁ",   # Odice
    "si": "ාඑු",   # Sinhalce
    "dv": "ހްޖެހި",   # Dhivehi
    "mr": "ाईू",   # Maratice
    "ne": "ाईू",   # Nepalce
    "be": "ўі",   # Belarusca
    "ky": "ӨӰ",   # Kırgızca
    "tg": "ӯқӣ",   # Tacikca
    "tt": "ӧҮ",   # Tatarca
    "mn": "ӨҰ",   # Moğolca
    "cv": "ӑӗ",   # Cuvasc
    "ku": "çğ",   # Kurmanduca
    "ckb": "پچژگ",   # Soranca
    "bal": "پچژگ",   # Baluccuca
    "skr": "",   # Saraikce
}