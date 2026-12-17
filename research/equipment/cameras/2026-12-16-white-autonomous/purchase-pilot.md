# White · стоит ли покупать камеру для кормушки

Сортавала · 16 декабря 2026 года · [Источники и фактические запросы](search-log.md)

**Покупку отложить. Испытать Green Feathers с ручной фокусировкой и сменным питанием 12 В.** При редком обслуживании проверить Reolink. Круглогодичный показ у White не доказан. Эта редакция уточняет приоритет [предыдущего сравнения](README.md) и заменяет [смету](costs.md) для данного сценария.

## Что произойдёт при нажатии «Смотреть сейчас»

| Комплект | Путь до зрителя и ограничения | Крупность птицы длиной 12 см |
|---|---|---|
| **Основной** · [Green Feathers GFWF3GB-BFBDLX](https://www.green-feathers.co.uk/products/wifi-bird-feeder-camera), чип 2026, 25 кадров/с вместо 15 | Камера постоянно питается. Кнопка открывает [RTSP третьего поколения](https://gethelp.green-feathers.co.uk/en-US/making-an-rtsp-stream-for-a-wi-fi-or-wired-ip-bird-box-camera-269879) через шлюз в браузер. Пробуждение не требуется. Адрес зависит от прошивки, работа с новым чипом [uncertain]. У Solar Wi-Fi RTSP исключён. Сеанс и число подключений — null. | [Ручной фокус](https://gethelp.green-feathers.co.uk/en-US/how-do-i-adjust-the-focus-of-my-camera-269157), 23 см приведены для примера. Настроить кадр шириной 40 см на жёрдочке. Птица займёт 30%, или 576 из 1920 пикселей. Точная дистанция и угол — null. |
| **Запасной** · [Reolink Altas PT Ultra](https://support.reolink.com/c/altas-pt-ultra/) + [обычный Home Hub](https://support.reolink.com/articles/32379509281561-Reolink-Home-Hub-Compatibility/) + RLA-BP1 и Solar Panel 3 | [Напрямую RTSP недоступен](https://support.reolink.com/articles/900000617826-Which-Reolink-Products-Support-CGI-RTSP-ONVIF/). Запрос шлюза к хабу [будит камеру](https://support.reolink.com/articles/900000630706-Introduction-to-RTSP/). Рекомендован тайм-аут ≥20 с. Через 5 минут сон и разрыв, нужен повтор. Камера допускает 2 основных и 10 дополнительных потоков. Лимит RTSP хаба — null. | Фиксированный объектив, 3840 пикселей, 90° по горизонтали. С 0,5 / 1 / 3 м получится 461 / 230 / 77 пикселей, или 12 / 6 / 2%. Минимальный фокус — null. [Совет проверить с 3 м](https://support.reolink.com/articles/900002055923-Blurry-Image-for-Fixed-Lens-Cameras/) касается размытия. |
| **Исключить пока** · [Birdfy Feeder 2 Pro](https://www.birdfy.com/products/birdfy-feeder-2-pro), одна двухобъективная Cam 2 Pro | [Веб-клиент](https://support.birdfy.com/birdfy-app/web-client/) требует входа. При наличии [Live Stream](https://support.birdfy.com/birdfy-app/introduction-birdfyapp/) владелец выбирает объектив и запускает эфир на YouTube/Facebook. Гость мог бы присоединиться к уже идущему эфиру [uncertain]. Пробуждение с сайта, публичное встраивание без входа, длительность и одновременность — null. | Портретный кадр 1536×1536, слежение в клипах. Масштаб в эфире, угол и ближняя граница резкости — null. Если ширина 40 см, получится 461 пиксель. |

Оценки [uncertain] для птицы боком в центре кадра до уменьшения видео. Пиксели = ширина видео × 12 / ширина сцены в см. В плеере шириной 1280 пикселей 30% дают 384 пикселя. Для всех трёх задержки старта и показа, число веб-зрителей и ревизии поставки — **null** в инструкциях и карточках. Запись по движению сохраняет прошлый визит, живой кадр может показать пустую кормушку.

## Зима и обслуживание

- **Green Feathers.** По [паспорту](https://www.green-feathers.co.uk/products/wifi-bird-feeder-camera) −20…+50 °C, IP54, корпус негерметичен. Нужны козырёк, сухие соединения и защищённый источник. Расход 1,5–1,7 Вт. За 168 ч без солнца нужно 252–286 Вт·ч. При доступности 60% номинала с учётом холода и потерь и резерве 20% блок 660 Вт·ч даст 317 Вт·ч, около 7,8 суток при 1,7 Вт. Смена еженедельно, заряд в тепле. Допуски конкретного блока — null.
- **Reolink.** IP65. В [инструкции 2024 года](https://m.reolink.com/files/docs/specs/QSG/reolink-altas-pt-ultra/EN-Reolink-Altas-PT-Ultra.pdf) от −10 °C. [Таблица ревизий](https://support.reolink.com/articles/900000517406-Introduction-to-the-Working-Environment-of-Reolink-Devices/) даёт −20…+55 °C для `BIPC_NT14BNO38MPW7SD13V18` и `BIPC_NT14BNO38MPW4SD13V9`. Ниже работа не обещана. Фиксированное отключение не установлено. [Гарантия](https://reolink.com/warranty-and-return/) исключает повреждения от экстремальных температур, важна причина поломки.
- Внутренние 72 Вт·ч [заряжаются при 0…45 °C](https://support.reolink.com/articles/360008149994-The-Charging-Temperature-of-Reolink-Battery-Powered-Cameras/). [RLA-BP1](https://reolink.com/us/product/rla-bp1/) даёт 92 Вт·ч, IP67, питание до −20 °C. [Заряд при −10…0 °C](https://support.reolink.com/articles/39385897842585-Reolink-RLA-BP1-Battery-Pack-Operating-Temperature-Guidelines/) ограничен, нужна панель ≥12 Вт и прогрев. Одного внешнего блока при тех же допущениях хватит на неделю при среднем расходе ≤0,263 Вт. [Заявленные 1,5 зарядки](https://support.reolink.com/articles/53114527304473-How-to-Charge-the-Reolink-RLA-BP1-Battery-Pack-and-Power-Your-Camera/) потребовали бы 108 Вт·ч, поэтому в расчёт не вошли.
- **Birdfy.** [Инструкция A0-20250311](https://support.birdfy.com/img/products/product-manual/birdfy-cam-2-pro-manual.pdf#page=11) на NI-8614/NI-8612 требует для зарядки температуру камеры и воздуха выше 0 °C. [Ранняя версия](https://support.birdfy.com/product/birdfy-feeder-2-series/specifications/) 2,4 ГГц и 1,5 А, новая двухдиапазонная и 2 А. Привязка индексов — null. IP66, −10…+45 °C, 9000 мА·ч, 3 Вт. [Четыре месяца](https://support.birdfy.com/product/birdfy-feeder-2-series/charging-guidance/) рассчитаны на десять клипов по 20 секунд в день. Для Birdfy и Altas фактический зимний интервал обслуживания и недельный запас при эфире — null. При тесте проверять ежедневно, после снегопада чистить.

## Права и оборудование в доме

Бесплатное наблюдение за птицами само по себе не устанавливает коммерческую цель. [Reolink](https://reolink.com/terms-conditions/) оставляет права на видео автору или правообладателю и ограничивает использование устройств личными некоммерческими целями. Эфир на сайте аренды может привлекать клиентов [uncertain]. Специальная техническая блокировка по этому признаку — null. Green Feathers [описывает вывод на сайт](https://gethelp.green-feathers.co.uk/en-US/live-stream-your-wifi-or-wired-ip-camera-to-youtube-%28or-elsewhere%29-271291), п. 11.2 [условий](https://www.green-feathers.co.uk/pages/t-cs) касается материалов самого производителя. Явное разрешение для сайта аренды у всех трёх, включая [Birdfy](https://www.birdfy.com/policies/terms-of-service), — null. До публикации уточнить применимые условия письменно.

**Схема теста.** Снаружи только автономное питание и Wi-Fi. В доме постоянно нужны электричество, роутер, интернет и шлюз. Для Altas ещё [Home Hub по Ethernet](https://support.reolink.com/articles/33952740443161-Reolink-Home-Hub-Series-FAQ/) в сухом помещении от −10 °C. Шлюз запрашивает один RTSP, исключает звук, обрезает кадр, при необходимости переводит [основной H.265](https://support.reolink.com/articles/900000638523-What-s-the-Format-of-the-RTSP-Video-Audio-that-Reolink-Cameras-Use/) в H.264. [MediaMTX](https://mediamtx.org/docs/features/proxy) отдаёт [WebRTC или HLS](https://mediamtx.org/docs/read/web-browsers) на HTTPS-страницу без регистрации и приложения. Для Altas увеличить [ожидание источника](https://mediamtx.org/docs/references/configuration-file) с 10 до 30 с. Следующие гости делят поток. Проверить остановку после последнего зрителя.

**Yoosee.** [Хаб исключает сторонние марки](https://store.reolink.com/home-hub-series/). Общий компьютер или сервер возможен [uncertain] при доступности обеих сетей. Для Yoosee модель, отдельный поток и права — null. Для домов нужны раздельные каналы и ключи.

## Сколько заложить

**Итог с доставкой в Сортавалу у всех — null.** [Shopozz](https://shopozz.ru/delivery) учитывает вес. Витрины показывали другие города. Ниже сценарий [uncertain], доставка 5 000 ₽ на комплект, ещё 5 000 ₽ на защиту и комплектующие для первых двух, 100 ₽/€.

- **Green Feathers — C + 37 250 ₽.** C — цена комплекта, null у всех пяти продавцов. Для двух блоков заложено по 13 625 ₽ за 12 В × 55 А·ч [по аналогии с Маркетом](https://market.yandex.ru/category/akkumulyatory-dlya-ibp-12-v-55-a-ch). Уличная пригодность этого товара не подтверждена.
- **Reolink — 90 195 ₽.** [Microless](https://ru.microless.com/en/product/reolink-altas-pt-ultra-4k-solar-security-camera-outdoor-360-pan-tilt-auto-tracking-long-lasting-battery-for-home-security-colorx-night-vision-ai-detection-home-hub-compatible-altas-pt-ultra/) 19 479 ₽, ориентир Абу-Даби. [Ozon HH0164](https://www.ozon.ru/product/reolink-home-hub-hh0164-8-kanal-wi-fi-zapis-6012375100/) 32 815 ₽ и около 2 902 ₽ сбора по выдаче. [Connect It](https://connectit.ie/products/security-camera-battery-booster-bundle-works-on-all-solar-cameras) 249,99 € за BP1 и Panel 3, доставка из Ирландии в РФ не подтверждена.
- **Birdfy — 26 490 ₽** при [цене Shopozz 21 490 ₽](https://shopozz.ru/items/206270659322-birdfy-solar-powered-bird-feeder-2-pro-with-ai-camera-green). Путь на сайт не подтверждён.

### Расходы для одной камеры в рублях

Значения в ячейках — **месяц / первый год Green Feathers / первый год Reolink**.

| Способ показа | 10 просмотров/день | 50 | 200 |
|---|---:|---:|---:|
| Трафик за 30 дней | 4,5 ГБ | 22,5 ГБ | 90 ГБ |
| Свой ПК, доступный защищённый сайт | 144 / C+39 002 / 91 947 | 144 / C+39 002 / 91 947 | 144 / C+39 002 / 91 947 |
| [Timeweb MSK Ultra 15 и IPv4](https://timeweb.cloud/services/vps-linux), 1 920 + 150 ₽ | 2 214 / C+63 842 / 116 787 | 2 214 / C+63 842 / 116 787 | 2 214 / C+63 842 / 116 787 |
| [Yandex Cloud Video](https://yandex.cloud/ru/docs/video/pricing) | 929 / C+48 555 / 101 500 | 4 068 / C+86 748 / 139 693 | 15 839 / C+229 956 / 282 901 |

**Допущения.** 30 дней, год 365 дней. Существующее оборудование вместе с зарядкой 25 Вт, условно 8 ₽/кВт·ч. Минута 2 Мбит/с даёт 15 МБ. Сеансы раздельные, 300 / 1500 / 6000 минут за месяц без накладных расходов. В примере Яндекса 2,60 ₽/мин источника и 1,054 ₽/ГБ, округление ГБ вверх помесячно. Без архива. [Приём сигнала](https://yandex.cloud/ru/docs/video/concepts/streams) требует отправителя, автоматический минутный запуск — null. Постоянная подача обойдётся в 112 320 ₽ за 30 дней только за обработку. Сначала свой ПК, при слабой отдаче интернета — сервер через закрытое соединение. Новый ПК, доплаты за трафик, работы, выезды и прочие сборы исключены.

## До оплаты

На демонстрационном комплекте сверить ревизии и прошивки. В сумерках снять мишень 12 см, проверить на телефоне. Предлагаемый минимум — четверть ширины плеера и различимый глаз. Проверить, что простое открытие страницы не будит камеру. Выполнить 10 запусков без движения и приложения после простоя, требовать свежий кадр ≤30 с и отставание ≤5 с. Проверить двух зрителей, шестую минуту, обрыв Wi-Fi и возврат в сон у Altas.

Неделя без солнца при зимней нагрузке до 200 запусков в сутки должна оставить ≥20% заряда. Закрыть фон физически, отключить слежение и микрофон, исключить аудиодорожку, людей, двор, архив, пароли и управление даже после перезапуска. При обслуживании отключать эфир. Если проверка провалена, права или поставка не подтверждены, покупку отложить. Резерв — подписанная запись при наличии прав.

[Источники и поисковые запросы](search-log.md)
