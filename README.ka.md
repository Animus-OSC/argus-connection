<p align="center">
  <a href="https://github.com/Animus-OSC"><img src="assets/argus.webp" width="100%" alt="ANIMUS OSC · Argus — პროგრამის შემოწმება Linux-ზე ქსელთან კავშირის გარეშე" /></a>
</p>

<p align="center">
  <a href="#სწრაფი-დაწყება">სწრაფი დაწყება</a> &nbsp;·&nbsp;
  <a href="https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1">RC 1</a> &nbsp;·&nbsp;
  <a href="https://github.com/Animus-OSC/argus-sdk">SDK</a>
  <br />
  <a href="README.md" lang="en">English</a> &nbsp;·&nbsp;
  <a href="README.ru.md" lang="ru">Русский</a> &nbsp;·&nbsp;
  <strong>ქართული</strong>
</p>

**Argus ამოწმებს, მიღებულია თუ არა ტესტების ყველა სავალდებულო ჯგუფის შედეგი.** ვთქვათ, თქვენმა პროგრამამ წარმატებით გაიარა მოდულური ტესტები, უსაფრთხოებისა და მანქანური სწავლების (ML) შემოწმებები. გეგმა მთელი პროცესის თავიდან ბოლომდე შემოწმებასაც (E2E) ითვალისწინებდა. თუ ამ ტესტის შედეგი აკლია, Argus ანგარიშში `e2e` ეტაპს `NOT_RUN` სტატუსით მონიშნავს და დააბრუნებს `BLOCKED` სტატუსს, თუმცა სამივე მიღებული შედეგი დადებითია.

[Argus 0.1.0 RC 1](https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1) წინასწარი ვერსიაა **Linux x86-64** პლატფორმისთვის. Go-ზე დაწერილი ბრძანების სტრიქონის პროგრამა (CLI) ადგილობრივ ფაილებს ქსელთან კავშირის გარეშე ამოწმებს. ტესტირების ექსპერიმენტული რეჟიმები მხოლოდ წინასწარ შერჩეულ ტესტებს უშვებს.

## სწრაფი დაწყება

Linux x86-64-ზე გახსენით Bash. დაგჭირდებათ `curl`, `sha256sum`, `tar`, gzip და `grep`. [არქივში](https://github.com/Animus-OSC/argus-connection/releases/download/v0.1.0-rc.1/argus_0.1.0_linux_amd64.tar.gz) შედის შესრულებადი ფაილი, სქემები და ორი მაგალითი. ქსელთან კავშირი მხოლოდ ჩამოსატვირთად გჭირდებათ. მაგალითების გასაშვებად არც Go-ს დაყენება დაგჭირდებათ, არც მოდელი და არც მომხმარებლის ანგარიში.

**პროგრამის გაშვებამდე** გაეცანით [ვერსიის აღწერას](https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1) და [პროგრამის წარმომავლობის შემოწმების მოთხოვნებს](docs/VERIFY-RELEASE.md). ეს ვერსია ადგილობრივად აიწყო. აწყობის სერვისისგან მისი წარმომავლობის დამადასტურებელი ჩანაწერი არ გვაქვს. ქვემოთ მითითებული საკონტროლო ჯამით შეამოწმებთ, გადმოიწერა თუ არა ზუსტად ეს არქივი.

```bash
(
  set -eu
  work=$(mktemp -d)
  cd "$work"
  url=https://github.com/Animus-OSC/argus-connection/releases/download/v0.1.0-rc.1
  file=argus_0.1.0_linux_amd64.tar.gz
  sha=5f12f929b4038a601a3a4dcd48e9f93cc4b1cffe93cf530429633a41b0290b6e
  curl -fsSL "$url/$file" -o "$file"
  printf '%s  %s\n' "$sha" "$file" | sha256sum -c -
  tar -xzf "$file"

  sample="$PWD/examples/audit-finalizer"
  pin=sha256:76028d172f4a5e95c17f4c8485bf6dab4b74a179055af72d11907917fa86a053
  for name in pass incomplete; do
    rc=0
    ./argus audit --plan "$sample/plan.json" --plan-sha256 "$pin" \
      --results "$sample/results-$name.json" --artifacts "$sample/evidence" \
      --out "$PWD/$name.md" || rc=$?
    printf '%s.md  exit %s\n' "$PWD/$name" "$rc"
    grep -F '| e2e |' "$name.md"
  done
)
```

ეკრანზე გამოჩნდება თითოეული ანგარიშის ფაილის გზა და E2E ეტაპის სტრიქონი. გახსენით ორივე Markdown ფაილი და შეადარეთ, როგორ შეამოწმა Argus შედეგების დამადასტურებელი ფაილები.

| ერთი და იგივე [დამტკიცებული გეგმა](examples/audit-finalizer/plan.json) | E2E ეტაპი | საბოლოო შედეგი | გასვლის კოდი |
| :--- | :--- | :--- | ---: |
| [ოთხივე ჯგუფმა წარმატებით გაიარა შემოწმება](examples/audit-finalizer/results-pass.json) | `PASS` | **PASS** | 0 |
| [სამმა წარმატებით გაიარა, მეოთხის შედეგი აკლია](examples/audit-finalizer/results-incomplete.json) | `NOT_RUN` | **BLOCKED** | 2 |

## როგორ შეამოწმოთ საკუთარი პროგრამა

1. **დაამტკიცეთ [გეგმა](schemas/audit-plan-v1.schema.json)** ტესტების გაშვებამდე. მიუთითეთ პროექტი, საწყისი კოდის კომიტი, გაშვების იდენტიფიკატორი და სავალდებულო ეტაპები. გამოთვალეთ გეგმის ფაილის SHA-256 საკონტროლო ჯამი და შედეგებისგან განცალკევებით შეინახეთ. ფაილის თითოეული ბაიტი მნიშვნელოვანია.
2. **შეაგროვეთ [ტესტირების მონაცემები](schemas/audit-results-v1.schema.json)** იმ პროგრამით, რომელიც ტესტებს უშვებს. თითოეული დასრულებული ეტაპისთვის მიუთითეთ გასვლის კოდი, შესრულებული შემოწმებების რაოდენობა და შედეგის დამადასტურებელი სულ მცირე ერთი ფაილი თავისი საკონტროლო ჯამით. ფაილების გზები მიუთითეთ იმ სანდო საქაღალდის მიმართ, სადაც ისინი ინახება.
3. **გაუშვით `argus audit`** ფაილების აბსოლუტური გზებით. პარამეტრით `--out` მიუთითეთ ახალი ფაილი. ზემოთ მოცემულ მაგალითში ჩასვით თქვენი ფაილების გზები და სანდო წყაროდან მიღებული `--plan-sha256` მნიშვნელობა. Argus არსებულ ანგარიშს არ გადაწერს.

Argus ტესტირების პროგრამისგან მიღებულ მონაცემებს ადგილობრივი შემოწმების შედეგებს ადარებს. თუ ფაილი შეიცვალა, მიღებული `PASS` სტატუსი შეიძლება `BLOCKED` სტატუსით შეიცვალოს. საკონტროლო ჯამით ვერ დაადგენთ, ვინ გაუშვა ტესტები. მონაცემთა ზუსტი ფორმატები იხილეთ [აუდიტის სპეციფიკაციაში](docs/AUDIT-CONTRACT.md) და [Python SDK-ში](https://github.com/Animus-OSC/argus-sdk).

### როგორ წავიკითხოთ ანგარიში CI-ში

საბოლოო შედეგს განსაზღვრავს ცხრილის პირველი სტრიქონი, რომლის პირობაც სრულდება. ანგარიშში თითოეული წარუმატებელი შემოწმებაც ჩანს.

| საბოლოო შედეგი | გასვლის კოდი | როგორ მოვიქცეთ |
| :--- | ---: | :--- |
| `UNCERTAIN` | 4 | თუ ოპერაციის შედეგი უცნობია, მის გამეორებამდე გაარკვიეთ, რა შესრულდა. |
| `BLOCKED` | 2 | შეამოწმეთ, ხომ არ აკლია რომელიმე ეტაპის შედეგი, ხელმისაწვდომია თუ არა ფაილები და ემთხვევა თუ არა საკონტროლო ჯამები. |
| `FAIL` | 1 | ტესტირება დასრულდა. შეისწავლეთ წარუმატებელი შემოწმების შედეგი. |
| `PASS` | 0 | ანგარიში დამტკიცებულ გეგმასა და დამადასტურებელი ფაილების საკონტროლო ჯამებთან ერთად შეინახეთ. |

**გასვლის კოდი 2 შეიძლება მიუთითებდეს არასწორ საწყის მონაცემებზე ან ჩაწერის შეცდომაზეც.** ასეთ შემთხვევაში ანგარიში შეიძლება არასრული იყოს ან საერთოდ არ შეიქმნას. [აუდიტის გასვლის კოდი](docs/INTEGRATIONS.md#ci-finalization) არტეფაქტების ატვირთვის შედეგისგან განცალკევებით აღრიცხეთ.

## ბრძანებები

| ბრძანება | დანიშნულება |
| :--- | :--- |
| `audit` | [ამოწმებს შედეგებსა და მათ დამადასტურებელ ფაილებს](docs/REPRODUCE.md) პროექტის კოდის გაშვების გარეშე. |
| `verify` | [წინასწარ განსაზღვრული ტიპის შესრულების დასტურს](docs/RECEIPTS.md) სანდო საკონტროლო ჯამით ამოწმებს. თუ წარუმატებელი ტესტის დასტური მართებულია, ბრძანებამ შეიძლება დააბრუნოს კოდი 0. |
| `demo` | უშვებს Python-ის ორ წინასწარ განსაზღვრულ ტესტს და შედეგს ადგილობრივ ჟურნალში ინახავს. |
| `run-profile` | [DataLab SDK-ის 33 დამტკიცებულ მოდულურ ტესტს](docs/SDK-UNIT-PROFILE.md) უშვებს ცალკე კლონირებული რეპოზიტორიის წინასწარ განსაზღვრული კომიტიდან. |

ბოლო ორი ბრძანებისთვის საჭიროა [წინასწარ მომზადებული Linux სისტემა](docs/QUALIFICATION.md), სადაც სახელთა სივრცეების შექმნა შესაძლებელია root-ის უფლებების გარეშე. დაგჭირდებათ Bubblewrap, `prlimit`, Git და Python 3.12. ამ ორ რეჟიმში თვითნებური ბრძანებების გაშვება შეუძლებელია. ტესტების შერჩევამდე გაეცანით [მოქმედ შეზღუდვებს](docs/KNOWN-LIMITATIONS.md).

## პროგრამის განვითარება

ბრძანებები გაუშვით რეპოზიტორიის ძირეული საქაღალდიდან Linux x86-64-ზე. გამოიყენეთ Go 1.26.12, Git და Python 3.12. Go-სთვის საჭირო პაკეტები რეპოზიტორიაშია. ქვემოთ მოცემული შემოწმებებისთვის დახურული ქვემოდულები არ გჭირდებათ.

<details>
<summary><strong>CLI-ის საცდელი ვერსიის აწყობა და საჯარო შემოწმებების გაშვება</strong></summary>

```bash
export GOTOOLCHAIN=local GOWORK=off GOENV=off GOPROXY=off
out=$(mktemp -d)
CGO_ENABLED=0 go build -mod=vendor -trimpath -buildvcs=false \
  -ldflags="-buildid= -X main.version=0.1.0-dev -X main.commit=$(git rev-parse HEAD)" \
  -o "$out/argus" ./cmd/argus
"$out/argus" --version
python3 -B scripts/regressions.py --go "$(command -v go)"
go vet -mod=vendor ./...
python3 -B scripts/check_cli.py "$out/argus"
python3 -B scripts/regressions.py
```

</details>

[არქიტექტურა](docs/ARCHITECTURE.md) · [SDK-სთან თავსებადობა](docs/SDK-COMPATIBILITY.md) · [რა არის უკვე დანერგილი](docs/STATUS.md) · [წვლილის შეტანა](CONTRIBUTING.md) · [დახმარება](SUPPORT.md)

Argus-ის საწყისი კოდი ვრცელდება [Apache-2.0 ლიცენზიით](LICENSE). რეპოზიტორიაში შეტანილ გარე პაკეტებს საკუთარი ლიცენზიები და [საავტორო უფლებების შესახებ ცნობები](NOTICE) უნარჩუნდება. [დამატებით დახურულ მოდულებზე](docs/REPOSITORIES.md) ცალკე პირობები ვრცელდება.

[Argus v0.1.0-ის ტექნიკური დავალება და მიღების კრიტერიუმები რუსულ ენაზე](docs/SPECIFICATION.ru.md)

---

<p align="center">
  <strong>Argus</strong> &nbsp;·&nbsp; <a href="https://github.com/Animus-OSC/argus-sdk">Argus SDK</a> &nbsp;·&nbsp; <a href="https://github.com/Animus-OSC/luka-sdk">Luka SDK</a>
  <br />
  <sub><a href="https://github.com/Animus-OSC">ANIMUS OSC</a> &nbsp;·&nbsp; <a href="CONTRIBUTING.md">წვლილის შეტანა</a> &nbsp;·&nbsp; <a href="SECURITY.md">უსაფრთხოება</a> &nbsp;·&nbsp; <a href="LICENSE">ლიცენზია · Apache-2.0</a></sub>
</p>
