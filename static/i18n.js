// Lumen: interfeys dilləri (AZ / EN / RU).
// Səhifə Azərbaycan dilində yazılıb; seçilmiş dildə mətn qovşaqları və placeholder-lər lüğətlə əvəz olunur.
// Dinamik hissələr (kartlar, statuslar, şöbə adları) MutationObserver ilə avtomatik tərcümə olunur.
// Server tərəfdə AI cavabları X-Lang başlığına görə seçilmiş dildə yazılır.
(function () {
  "use strict";
  // [az, en, ru]: uzun ifadələr əvvəl yoxlanır
  const T = [
    // ---- başlıq və naviqasiya ----
    ["BDU · Lumen: tələbə müraciətləri", "BSU · Lumen: student requests", "БГУ · Lumen: обращения студентов"],
    ["Bakı Dövlət", "Baku State", "Бакинский государственный"],
    ["Universiteti", "University", "университет"],
    ["Ana səhifə", "Home", "Главная"],
    ["Salam", "Hello", "Здравствуйте"],
    ["Bəlkə sualınızın cavabı artıq var", "Maybe your question already has an answer", "Возможно, ответ на ваш вопрос уже есть"],
    ["Hazır cavab", "Ready answer", "Готовый ответ"],
    ["Bu müraciətdə", "In this request", "В этом обращении"],
    ["Müraciətlərim", "My requests", "Мои обращения"],
    ["Kömək", "Help", "Помощь"],
    ["Çıxış", "Log out", "Выйти"],
    ["Tələbə menyusu", "Student menu", "Меню студента"],
    ["Lumen · tələbə müraciətləri", "Lumen · student requests", "Lumen · обращения студентов"],
    // ---- giriş, qeydiyyat ----
    ["E-poçt və ya istifadəçi adı", "Email or username", "E-mail или имя пользователя"],
    ["Parolu unutmusunuz?", "Forgot your password?", "Забыли пароль?"],
    ["Tələbəsiniz və hesabınız yoxdur?", "Are you a student without an account?", "Вы студент и у вас нет аккаунта?"],
    ["Qeydiyyatdan keçin", "Sign up", "Зарегистрируйтесь"],
    ["Daxil ol", "Sign in", "Войти"],
    ["Daxil olun", "Sign in", "Войдите"],
    ["Parol", "Password", "Пароль"],
    ["Şifrə", "Password", "Пароль"],
    ["Tələbə qeydiyyatı", "Student registration", "Регистрация студента"],
    ["LMS-də qeyd olunan e-poçtunuzu yazın. Adınız, fakültəniz və ixtisasınız avtomatik gələcək.",
      "Enter the email registered in the LMS. Your name, faculty and major will be filled in automatically.",
      "Введите e-mail, указанный в LMS. Имя, факультет и специальность подставятся автоматически."],
    ["E-poçta gələn 6 rəqəmli kod", "6-digit code from your email", "6-значный код из письма"],
    ["E-poçta gələn 6 rəqəmli kodu yazın", "Enter the 6-digit code from your email", "Введите 6-значный код из письма"],
    ["Kodu yenidən göndər", "Resend code", "Отправить код повторно"],
    ["Kod göndər", "Send code", "Отправить код"],
    ["Parol təyin edin", "Set a password", "Задайте пароль"],
    ["Ən azı 8 simvol, içində hərf və rəqəm olsun.", "At least 8 characters, with letters and numbers.", "Минимум 8 символов, буквы и цифры."],
    ["Qeydiyyatı tamamla", "Complete registration", "Завершить регистрацию"],
    ["Hesabınız var?", "Already have an account?", "Уже есть аккаунт?"],
    ["Şöbə əməkdaşları qeydiyyatdan keçmir: onların hesablarını admin verir.",
      "Staff do not register: their accounts are issued by the administrator.",
      "Сотрудники не регистрируются: аккаунты выдаёт администратор."],
    ["Parolu yeniləmək", "Reset password", "Сброс пароля"],
    ["Hesabınızın e-poçtunu yazın: ora parolu yeniləmək üçün kod göndəriləcək.",
      "Enter your account email: we will send a reset code there.",
      "Введите e-mail аккаунта: мы отправим туда код для сброса."],
    ["Yeni parol", "New password", "Новый пароль"],
    ["Parolu yenilə", "Reset password", "Обновить пароль"],
    ["Girişə qayıt", "Back to sign in", "Вернуться ко входу"],
    ["Şöbə əməkdaşısınızsa və parolu unutmusunuzsa, admin (Sənədlər və Müraciətlərlə iş şöbəsi) ilə əlaqə saxlayın.",
      "If you are staff and forgot your password, contact the administrator (Documents and Requests Office).",
      "Если вы сотрудник и забыли пароль, обратитесь к администратору (Отдел документов и обращений)."],
    ["Məlumatlarınız LMS-dən götürüldü", "Your details were taken from the LMS", "Ваши данные взяты из LMS"],
    ["Xoş gəldiniz", "Welcome", "Добро пожаловать"],
    ["Parolunuz yeniləndi", "Your password has been reset", "Пароль обновлён"],
    ["E-poçt ünvanını düzgün yazın", "Enter a valid email address", "Введите корректный e-mail"],
    ["E-poçtu (və ya istifadəçi adını) və parolu daxil edin", "Enter your email (or username) and password", "Введите e-mail (или имя пользователя) и пароль"],
    ["Parol ən azı 8 simvol olmalı, içində hərf və rəqəm olmalıdır", "Password must be at least 8 characters with letters and numbers", "Пароль: минимум 8 символов, буквы и цифры"],
    ["E-poçt", "Email", "E-mail"],
    // ---- ana səhifə ----
    ["Probleminizi öz sözlərinizlə yazın. Hara müraciət edəcəyinizi bilməyə ehtiyac yoxdur: sistem özü müəyyən edəcək.",
      "Describe your problem in your own words. You don't need to know where to apply: the system will decide.",
      "Опишите проблему своими словами. Не нужно знать, куда обращаться: система определит сама."],
    ["Probleminizi və ya sualınızı yazın...", "Type your problem or question...", "Напишите проблему или вопрос..."],
    ["Probleminiz və ya sualınız", "Your problem or question", "Ваша проблема или вопрос"],
    ["Yeni müraciət", "New request", "Новое обращение"],
    ["Davam et", "Continue", "Продолжить"],
    ["Göndər", "Send", "Отправить"],
    ["Tez-tez yazılan mövzular", "Common topics", "Частые темы"],
    ["Təqaüd gecikir", "Scholarship delayed", "Задержка стипендии"],
    ["İmtahan nəticəsi", "Exam result", "Результат экзамена"],
    ["LMS parolu", "LMS password", "Пароль LMS"],
    ["Son müraciətlərim", "My recent requests", "Последние обращения"],
    ["Hamısı", "All", "Все"],
    ["Hələ müraciətiniz yoxdur. Yuxarıda probleminizi yazın", "No requests yet. Describe your problem above", "Обращений пока нет. Опишите проблему выше"],
    ["Hələ müraciətiniz yoxdur", "No requests yet", "Обращений пока нет"],
    ["Yuxarıdakı sahədə probleminizi yazın, qalanını sistem edəcək", "Describe your problem above, the system will do the rest", "Опишите проблему выше, остальное система сделает сама"],
    // ---- AI təhlili ----
    ["AI müraciətinizi oxuyur", "AI is reading your request", "ИИ читает ваше обращение"],
    ["düşünür", "thinking", "думает"],
    ["Siz yazdınız", "You wrote", "Вы написали"],
    ["AI belə başa düşdü", "AI understood it as", "ИИ понял так"],
    ["Hara gedəcək", "Where it goes", "Куда направится"],
    ["AI əminliyi", "AI confidence", "Уверенность ИИ"],
    ["yüksək prioritet", "high priority", "высокий приоритет"],
    ["orta prioritet", "medium priority", "средний приоритет"],
    ["aşağı prioritet", "low priority", "низкий приоритет"],
    ["Bəli, düzgündür, göndər", "Yes, correct, send", "Да, верно, отправить"],
    ["Düzəlt", "Edit", "Исправить"],
    ["Təhlil", "Analysis", "Анализ"],
    ["açar sözlər", "keywords", "ключевые слова"],
    ["AI tam əmin deyil, ona görə əməkdaş müraciətinizi oxuyub doğru şöbəyə yönləndirəcək",
      "AI is not fully sure, so a staff member will read your request and route it to the right office",
      "ИИ не вполне уверен, поэтому сотрудник прочитает обращение и направит его в нужный отдел"],
    ["Əlavə et və yenidən oxu", "Add and re-read", "Добавить и перечитать"],
    ["Hazır saxlayın", "Have ready", "Подготовьте"],
    ["Şöbə bunu sizdən istəyə bilər", "The office may ask you for it", "Отдел может это запросить"],
    ["Mətndə başqa şöbəyə aid məsələ də var", "Your text also mentions an issue for another office", "В тексте есть вопрос для другого отдела"],
    ["ayrıca müraciət", "separate request", "отдельное обращение"],
    ["Müraciətdə", "The request has", "В обращении"],
    ["ayrı məsələ var, hər biri ayrıca yoxlanacaq", "separate issues; each will be checked", "отдельных вопроса, каждый будет проверен"],
    ["Mətndə AI-ya göstəriş vermə cəhdi aşkarlandı: kateqoriya və prioritet qaydalarla təyin olundu",
      "An attempt to instruct the AI was detected: category and priority were set by rules",
      "Обнаружена попытка дать ИИ указания: категория и приоритет заданы правилами"],
    ["Müraciət mətni ən azı 5 simvol olmalıdır", "The request must be at least 5 characters", "Обращение должно быть не короче 5 символов"],
    ["Müraciətiniz göndərildi", "Your request has been sent", "Ваше обращение отправлено"],
    ["müraciət göndərildi", "requests sent", "обращения отправлены"],
    // ---- hazır cavab / FAQ / Lumen AI ----
    ["Lumen AI cavabı", "Lumen AI answer", "Ответ Lumen AI"],
    ["Kömək etdi", "This helped", "Помогло"],
    ["Yox, müraciət göndərmək istəyirəm", "No, I want to send a request", "Нет, хочу отправить обращение"],
    ["Xeyr, müraciət göndərmək istəyirəm", "No, I want to send a request", "Нет, хочу отправить обращение"],
    ["Bəli, bu kifayətdir", "Yes, that's enough", "Да, этого достаточно"],
    ["Əla! Müraciət göndərilmədi, sualınız cavablandı", "Great! No request needed, your question is answered", "Отлично! Обращение не понадобилось, ответ получен"],
    ["Əla, müraciət göndərilmədi", "Great, no request was sent", "Отлично, обращение не отправлено"],
    ["Rəsmi məlumatlarda cavab tapmadım", "I couldn't find an answer in the official information", "Ответа в официальных данных не нашлось"],
    ["Bu sualı müraciət kimi göndərək: AI onu aidiyyəti şöbəyə (ehtimal ki,", "Let's send this as a request: AI will route it to the relevant office (probably", "Отправим это как обращение: ИИ направит его в нужный отдел (вероятно,"],
    [") yönləndirəcək və cavabı \"Müraciətlərim\"də görəcəksiniz.", ") and you'll see the answer in \"My requests\".", "), а ответ появится в «Мои обращения»."],
    ["Cavab tam olmaya bilər: dəqiqləşdirmək üçün sualı müraciət kimi göndərə bilərsiniz", "The answer may be incomplete: you can send the question as a request", "Ответ может быть неполным: можно отправить вопрос как обращение"],
    ["Sualı göndər", "Send question", "Отправить вопрос"],
    ["Müraciət kimi göndər", "Send as a request", "Отправить как обращение"],
    ["Dəqiqləşdir: müraciət göndər", "Clarify: send a request", "Уточнить: отправить обращение"],
    ["BDU-nun rəsmi məlumatları əsasında cavab verir", "Answers based on official BSU information", "Отвечает на основе официальных данных БГУ"],
    ["Lumen AI söhbəti", "Lumen AI chat", "Чат Lumen AI"],
    ["Lumen AI-ya sual", "Question for Lumen AI", "Вопрос Lumen AI"],
    ["Sualınızı yazın...", "Type your question...", "Напишите вопрос..."],
    ["Salam! BDU ilə bağlı sualınızı yazın: ödənişlər, sənədlər, yataqxana, kitabxana, fakültələr. Şəxsi problem yazsanız, onu müraciət kimi aidiyyəti şöbəyə göndərməyə kömək edəcəm.",
      "Hi! Ask me anything about BSU: payments, documents, dormitory, library, faculties. If you describe a personal problem, I'll help you send it to the right office as a request.",
      "Здравствуйте! Спросите о БГУ: оплата, документы, общежитие, библиотека, факультеты. Если опишете личную проблему, помогу отправить её как обращение в нужный отдел."],
    ["Bu, şəxsi müraciətə oxşayır: məsələnin həlli üçün aidiyyəti şöbə (ehtimal ki,", "This looks like a personal request: it needs the relevant office (probably", "Похоже на личное обращение: нужен профильный отдел (вероятно,"],
    [") lazımdır.", ").", ")."],
    ["Bu barədə BDU-nun rəsmi məlumatlarında cavab tapmadım. Sualı müraciət kimi göndərə bilərəm.", "I couldn't find this in official BSU information. I can send your question as a request.", "В официальных данных БГУ ответа нет. Могу отправить вопрос как обращение."],
    ["Bağlantı xətası. Bir az sonra yenidən yazın", "Connection error. Please try again later", "Ошибка соединения. Попробуйте позже"],
    ["Mənbə", "Source", "Источник"],
    ["BDU rəsmi məlumatı", "official BSU information", "официальные данные БГУ"],
    ["Lumen müraciət sistemi", "Lumen request system", "Система обращений Lumen"],
    ["Rəsmi cavab Azərbaycan dilindədir", "The official answer is in Azerbaijani", "Официальный ответ на азербайджанском"],
    // ---- izləmə ----
    ["Müraciətinizi izləyin", "Track your request", "Отслеживание обращения"],
    ["Müraciətin mərhələləri", "Request stages", "Этапы обращения"],
    ["Müraciət qeydə alındı", "Request registered", "Обращение зарегистрировано"],
    ["Aidiyyəti şöbəyə ötürüldü", "Sent to the responsible office", "Передано в профильный отдел"],
    ["Məsələ üzrə araşdırma və iş aparılır", "The issue is being investigated", "Ведётся работа по вопросу"],
    ["Yekun rəy və ya həll təqdim olundu", "A final answer or solution was given", "Дан окончательный ответ или решение"],
    ["Müraciət tamamlandı", "Request completed", "Обращение завершено"],
    ["Ümumi irəliləyiş", "Overall progress", "Общий прогресс"],
    ["Gözlənilən tamamlanma", "Expected completion", "Ожидаемое завершение"],
    ["Bu müraciət gözlənilən vaxtdan gecikir.", "This request is past its expected time.", "Обращение задерживается."],
    ["Problem həll olunmadı", "Problem not solved", "Проблема не решена"],
    ["Nə həll olunmadı?", "What wasn't solved?", "Что не решено?"],
    ["Yenidən aç", "Reopen", "Открыть заново"],
    ["Cavabdeh şöbə", "Responsible office", "Ответственный отдел"],
    ["Təfərrüatlar", "Details", "Подробности"],
    ["Əlaqə", "Contact", "Контакт"],
    ["Status", "Status", "Статус"],
    ["Hazırda", "Current", "Сейчас"],
    ["Tamamlandı", "Done", "Выполнено"],
    ["Gözlənilir", "Pending", "Ожидается"],
    ["Yenilənmə", "Updated", "Обновлено"],
    ["Cavab", "Answer", "Ответ"],
    ["Müraciət №", "Request №", "Обращение №"],
    ["Müraciət yenidən açıldı və şöbəyə qaytarıldı.", "The request was reopened and returned to the office.", "Обращение открыто заново и возвращено в отдел."],
    ["Qısaca yazın: nə həll olunmadı?", "Briefly: what wasn't solved?", "Кратко: что не решено?"],
    // ---- kömək ----
    ["Kömək: tez-tez verilən suallar", "Help: frequently asked questions", "Помощь: частые вопросы"],
    ["Cavablar BDU-nun rəsmi məlumatlarına əsaslanır, hər birinin mənbəyi göstərilib. Sualınızın cavabı yoxdursa,",
      "Answers are based on official BSU information with sources shown. If your question isn't here,",
      "Ответы основаны на официальных данных БГУ, источник указан. Если ответа нет,"],
    ["müraciət yazın", "send a request", "напишите обращение"],
    ["Yüklənir...", "Loading...", "Загрузка..."],
    ["Suallar yüklənmədi", "Questions could not be loaded", "Не удалось загрузить вопросы"],
    // ---- böhran ----
    ["Siz tək deyilsiniz", "You are not alone", "Вы не одни"],
    ["Həyatınız təhlükədədirsə,", "If your life is in danger,", "Если ваша жизнь в опасности,"],
    ["indi", "now", "сейчас"],
    ["-yə zəng edin. Müraciətiniz psixoloji yardım sektoruna məxfi şəkildə və yüksək prioritetlə gedəcək.",
      ". Your request will go to the psychological support unit confidentially and with high priority.",
      ". Обращение конфиденциально и с высоким приоритетом поступит в службу психологической помощи."],
    ["Xidmət pulsuz və məxfidir.", "The service is free and confidential.", "Услуга бесплатна и конфиденциальна."],
    // ---- şöbə paneli (əsas düymələr) ----
    ["müraciətlər", "requests", "обращения"],
    ["Əməliyyatlar", "Actions", "Действия"],
    ["İcraya götür", "Start work", "Взять в работу"],
    ["AI qaralama", "AI draft", "Черновик ИИ"],
    ["Cavabı göndər", "Send answer", "Отправить ответ"],
    ["Başqa şöbəyə ötür", "Forward to another office", "Передать в другой отдел"],
    ["Ötür", "Forward", "Передать"],
    ["Tələbənin mətni", "Student's text", "Текст студента"],
    ["Xülasə", "Summary", "Резюме"],
    ["Tələbəyə cavab...", "Answer to the student...", "Ответ студенту..."],
    ["Müraciət seçin.", "Select a request.", "Выберите обращение."],
    ["Daxil olan müraciətlər", "Incoming requests", "Входящие обращения"],
    ["Yönləndirilməli müraciətlər", "Requests to route", "Обращения для распределения"],
    ["Şöbələr üzrə", "By office", "По отделам"],
    ["Kateqoriyalar üzrə", "By category", "По категориям"],
    ["Problem radarı", "Problem radar", "Радар проблем"],
    ["Gecikən müraciətlər", "Overdue requests", "Просроченные обращения"],
    ["Bütün müraciətlər", "All requests", "Все обращения"],
    ["Cəmi müraciət", "Total requests", "Всего обращений"],
    ["Rəhbərlik", "Management", "Руководство"],
    // ---- v17: sənəd, qiymət, bildiriş, şöbə seçimi ----
    ["Süni intellekt ilə təhlil edildi.", "Analysed by AI.", "Проанализировано ИИ."],
    ["Sistemin qaydaları ilə təhlil edildi.", "Analysed by system rules.", "Проанализировано правилами системы."],
    ["Qərar sistemin qaydaları ilə verildi.", "Decided by system rules.", "Решение принято правилами системы."],
    ["Məxfilik üçün mətniniz xarici AI xidmətinə göndərilmədi.", "For privacy, your text was not sent to an external AI service.", "Ради конфиденциальности текст не отправлялся во внешний ИИ."],
    ["Mətni düzəlt", "Edit text", "Изменить текст"],
    ["Şöbə səhvdir", "Wrong office", "Не тот отдел"],
    ["Müraciətiniz nə haqdadır?", "What is your request about?", "О чём ваше обращение?"],
    ["Seçdiyiniz mövzunun şöbəsinə birbaşa gedəcək.", "It will go directly to the office for the topic you choose.", "Оно уйдёт прямо в отдел выбранной темы."],
    ["Seçin...", "Choose...", "Выберите..."],
    ["Bir sual", "One question", "Один вопрос"],
    ["Cavabınız...", "Your answer...", "Ваш ответ..."],
    ["Sənədlər", "Documents", "Документы"],
    ["Tövsiyə", "Recommended", "Рекомендуется"],
    ["Sənəd əlavə et (PDF, JPG, PNG, 3 MB-a qədər)", "Attach a document (PDF, JPG, PNG, up to 3 MB)", "Прикрепить документ (PDF, JPG, PNG, до 3 МБ)"],
    ["Sənəd əlavə olundu.", "Document attached.", "Документ прикреплён."],
    ["Fayl 3 MB-dan böyük olmamalıdır", "The file must be under 3 MB", "Файл должен быть меньше 3 МБ"],
    ["Yalnız PDF, JPG və PNG faylları qəbul olunur", "Only PDF, JPG and PNG files are accepted", "Принимаются только PDF, JPG и PNG"],
    ["Tələbə sənəd əlavə edib", "Student attached a document", "Студент прикрепил документ"],
    ["Tələbə sənəd əlavə etdi", "Student attached a document", "Студент прикрепил документ"],
    ["Tələbə sənəd əlavə etməyib.", "No documents attached.", "Документы не прикреплены."],
    ["Cavab sizə kömək etdi?", "Did the answer help you?", "Ответ помог вам?"],
    ["İstəsəniz, qısa rəy yazın...", "Optional short feedback...", "Короткий отзыв (по желанию)..."],
    ["Qiyməti göndər", "Send rating", "Отправить оценку"],
    ["Qiymətiniz", "Your rating", "Ваша оценка"],
    ["Təşəkkür edirik! Qiymətiniz şöbəyə çatdı.", "Thank you! Your rating was sent to the office.", "Спасибо! Оценка передана в отдел."],
    ["Təşəkkür edirik!", "Thank you!", "Спасибо!"],
    ["Tələbə cavabı qiymətləndirdi", "Student rated the answer", "Студент оценил ответ"],
    ["Tələbənin qiyməti", "Student's rating", "Оценка студента"],
    ["Bildirişlər", "Notifications", "Уведомления"],
    ["Hələ bildiriş yoxdur.", "No notifications yet.", "Уведомлений пока нет."],
    ["Tələbə şöbəni özü seçdi", "Student chose the office", "Студент сам выбрал отдел"],
    ["AI təklifi", "AI suggestion", "Предложение ИИ"],
    ["Psixoloqa məxfi müraciət göndər", "Send a confidential request to a psychologist", "Отправить конфиденциальное обращение психологу"],
    ["BDU Psixoloji Yardım Sektoru", "BSU Psychological Support Unit", "Сектор психологической помощи БГУ"],
    ["Bu müraciət artıq göndərilib", "This request has already been sent", "Это обращение уже отправлено"],
    ["Parol bərpası üçün poçt xidməti qurulmayıb. Sənədlər və Müraciətlərlə iş şöbəsinə müraciət edin.",
      "Email is not configured for password reset. Please contact the Documents and Requests Office.",
      "Почта для сброса пароля не настроена. Обратитесь в отдел документов и обращений."],
    ["Hərbi qeydiyyat", "Military registration", "Воинский учёт"],
    ["Hərbi səfərbərlik şöbəsi", "Military Mobilization Office", "Отдел военной мобилизации"],
    // ---- v25: 112 kartı tam tərcümə ----
    ["Həyati təhlükə varsa, indi 112-yə zəng edin.", "If life is in danger, call 112 now.", "Если есть угроза жизни, звоните 112."],
    ["Müraciətiniz də yüksək prioritetlə aidiyyəti şöbəyə göndəriləcək, amma şöbə təcili xidmət deyil.", "Your request will also go to the responsible department with high priority, but the department is not an emergency service.", "Ваше обращение также уйдёт в отдел с высоким приоритетом, но отдел не является экстренной службой."],
    ["Yanğın: binanı dərhal tərk edin, lifti istifadə etməyin və 112-yə zəng edin.", "Fire: leave the building now, do not use the lift, and call 112.", "Пожар: немедленно покиньте здание, не пользуйтесь лифтом и звоните 112."],
    ["Qaz iyi: işığı və elektrik cihazlarını yandırıb-söndürməyin, pəncərəni açın, otağı tərk edin və 112-yə zəng edin.", "Gas smell: do not switch lights or appliances on or off, open the window, leave the room and call 112.", "Запах газа: не включайте и не выключайте свет и приборы, откройте окно, покиньте помещение и звоните 112."],
    ["Elektrik təhlükəsi: naqilə toxunmayın, mümkünsə əsas açarı söndürün, başqalarını uzaq tutun və 112-yə zəng edin.", "Electrical danger: do not touch the wire, switch off the main breaker if you can, keep others away and call 112.", "Опасность тока: не трогайте провод, по возможности отключите рубильник, не подпускайте людей и звоните 112."],
    ["Tibbi təcili hal: 112-yə zəng edin, xəstəni tək qoymayın.", "Medical emergency: call 112 and do not leave the person alone.", "Неотложная медицинская ситуация: звоните 112, не оставляйте человека одного."],
    ["Zorakılıq və ya hədə: təhlükəsiz yerə keçin və 112-yə zəng edin.", "Violence or threat: move to a safe place and call 112.", "Насилие или угроза: перейдите в безопасное место и звоните 112."],
    ["Su basması: elektrik cihazlarından uzaq durun, mümkünsə elektriki söndürün; təhlükə varsa 112-yə zəng edin.", "Flooding: stay away from electrical appliances, switch off the power if you can; call 112 if there is danger.", "Затопление: держитесь подальше от электроприборов, по возможности отключите электричество; при опасности звоните 112."],
    // ---- v23 ----
    ["Bu mesaj şöbəyə göstərilmədi.", "This message was not shown to the department.", "Это сообщение не показано отделу."],
    ["Bu mesajı psixoloqa məxfi göndər", "Send this message to the psychologist confidentially", "Отправить это сообщение психологу конфиденциально"],
    ["Bu mesajı Etika komissiyasına məxfi göndər", "Send this message to the Ethics committee confidentially", "Отправить это сообщение в Этическую комиссию конфиденциально"],
    ["myGov-da alınmadı: dekanlığa müraciət göndər", "Couldn't get it on myGov: send a request to the dean's office", "Не получилось в myGov: отправить обращение в деканат"],
    ["myGov-da al", "Get it on myGov", "Получить в myGov"],
    ["112-yə zəng et", "Call 112", "Позвонить 112"],
    ["Parolu dəyiş", "Change password", "Сменить пароль"],
    ["Parol", "Password", "Пароль"],
    ["Kim baxıb", "Viewed by", "Кто просматривал"],
    ["Daxili qeyd:", "Internal note:", "Внутренняя заметка:"],
    ["Məxfi şikayət.", "Confidential complaint.", "Конфиденциальная жалоба."],
    ["Əməkdaş hesabları", "Staff accounts", "Учётные записи сотрудников"],
    ["Parolu sıfırla", "Reset password", "Сбросить пароль"],
    // ---- v20: canlı söhbət, qaranlıq rejim ----
    ["AI yazışmanı yekun cavab kimi \"Cavab\" sahəsinə yazacaq: yoxlayıb göndərin.", "AI will turn the chat into a final answer in the \"Answer\" field: review and send it.", "ИИ превратит переписку в итоговый ответ в поле «Ответ»: проверьте и отправьте."],
    ["Söhbətin nəticəsi cavab sahəsinə yazıldı: yoxlayıb \"Cavabı göndər\" basın.", "The chat result was written to the answer field: review it and press \"Send answer\".", "Итог переписки записан в поле ответа: проверьте и нажмите «Отправить ответ»."],
    ["Söhbəti bitir: cavaba köçür", "End chat: copy to answer", "Завершить чат: перенести в ответ"],
    ["Söhbətdə hələ şöbənin cavabı yoxdur.", "The department has not replied in the chat yet.", "Отдел ещё не ответил в чате."],
    ["Müraciətiniz təcilidir: şöbə əməkdaşı ilə burada birbaşa yazışa bilərsiniz.", "Your request is urgent: you can chat with the department here directly.", "Ваше обращение срочное: здесь можно напрямую переписываться с отделом."],
    ["Şöbə hazırda oflayndır: mesajınız qalacaq", "The department is offline now: your message will be kept", "Отдел сейчас не в сети: ваше сообщение сохранится"],
    ["Təcili (yüksək prioritetli) müraciətlərdə söhbət avtomatik açıqdır.", "Chat opens automatically for urgent (high-priority) requests.", "Для срочных (высокий приоритет) обращений чат открывается автоматически."],
    ["Canlı söhbət açıldı: tələbə artıq yaza bilər.", "Live chat opened: the student can write now.", "Чат открыт: студент теперь может писать."],
    ["Tələbə ilə canlı söhbət aç", "Open live chat with the student", "Открыть чат со студентом"],
    ["Qaranlıq / işıqlı rejim", "Dark / light mode", "Тёмная / светлая тема"],
    ["Şöbə onlayndır", "Department is online", "Отдел в сети"],
    ["Söhbət bağlıdır", "Chat is closed", "Чат закрыт"],
    ["Söhbəti bağla", "Close chat", "Закрыть чат"],
    ["Söhbət bağlandı.", "Chat closed.", "Чат закрыт."],
    ["Təcili müraciət", "Urgent request", "Срочное обращение"],
    ["Hələ mesaj yoxdur.", "No messages yet.", "Сообщений пока нет."],
    ["Şöbəyə yazın...", "Write to the department...", "Напишите отделу..."],
    ["Tələbəyə yazın...", "Write to the student...", "Напишите студенту..."],
    ["Canlı söhbət", "Live chat", "Чат"],
    ["Yeni mesaj", "New message", "Новое сообщение"],
    ["Mesaj", "Message", "Сообщение"],
    // ---- v19 ----
    ["Cavab müddəti", "Response due", "Срок ответа"],
    ["gün qalıb", "days left", "дн. осталось"],
    ["gün gecikir", "days overdue", "дн. просрочено"],
    ["bu gün bitir", "due today", "истекает сегодня"],
    ["AI əmin deyil", "AI is not sure", "ИИ не уверен"],
    ["yönləndirməni yoxlayın", "check the routing", "проверьте направление"],
    ["Rəhbərlikdən xatırlatma", "Reminder from management", "Напоминание от руководства"],
    ["Səbəb bildirilib", "Reason given", "Причина указана"],
    ["yeni tarix", "new date", "новая дата"],
    ["Cavab verilib.", "Answered.", "Ответ дан."],
    ["Gecikmənin səbəbini və yeni tarixi bildir", "Report the reason for delay and a new date", "Указать причину задержки и новую дату"],
    ["Səbəb", "Reason", "Причина"],
    ["Yeni tarix", "New date", "Новая дата"],
    ["Tələbə səbəbi görmür, yalnız yeni tarixi görür.", "The student sees only the new date, not the reason.", "Студент видит только новую дату, не причину."],
    ["Şöbəyə xatırlat", "Remind the office", "Напомнить отделу"],
    ["Xatırlatma göndər", "Send reminder", "Отправить напоминание"],
    ["Xatırlatma şöbəyə göndərildi.", "Reminder sent to the office.", "Напоминание отправлено отделу."],
    ["Bu gün xatırlatma göndərilib", "A reminder was sent today", "Напоминание отправлено сегодня"],
    ["xatırlatma göndərilib", "reminder(s) sent", "напоминаний отправлено"],
    ["Məxfi müraciət: xatırlatmada yalnız nömrə və gecikmə yazılır.", "Confidential request: the reminder only states the number and delay.", "Конфиденциальное обращение: в напоминании только номер и просрочка."],
    ["Başqa şöbəyə ötür", "Forward to another office", "Передать в другой отдел"],
    ["Şöbə seçin...", "Choose an office...", "Выберите отдел..."],
    ["Qısa səbəb (məs. təqaüd məsələsi Maliyyəyə aiddir)", "Short reason (e.g. scholarship issue belongs to Finance)", "Краткая причина (напр. стипендия относится к финансам)"],
    ["Ötürmənin qısa səbəbini yazın.", "Write a short reason for forwarding.", "Укажите краткую причину передачи."],
    ["Cavab göndərilib. Tələbə razı qalmasa, müraciəti yenidən aça bilər.", "Answer sent. The student can reopen the request if not satisfied.", "Ответ отправлен. Студент может переоткрыть обращение."],
    ["Psixoloq müraciətinizi", "The psychologist proposes forwarding your request to", "Психолог предлагает передать обращение в"],
    ["şöbəsinə ötürməyi təklif edir.", "office.", "отдел."],
    ["Razı olsanız, həmin şöbə müraciətinizin mətnini görəcək. Razı olmasanız, müraciət psixoloqda qalır.", "If you agree, that office will see your request text. If not, it stays with the psychologist.", "Если согласитесь, отдел увидит текст обращения. Если нет, оно останется у психолога."],
    ["Razıyam", "I agree", "Согласен(на)"],
    ["Razı deyiləm", "I don't agree", "Не согласен(на)"],
    ["Bu arayışı dekanlığa getmədən onlayn ala bilərsiniz.", "You can get this certificate online without visiting the dean's office.", "Эту справку можно получить онлайн, без похода в деканат."],
    ["Təhsil aldığınıza dair arayış", "Certificate of enrollment", "Справка об обучении"],
    ["Arayışı al", "Get the certificate", "Получить справку"],
    ["Bu mənə uyğun deyil, müraciət göndər", "This doesn't fit me, send a request", "Мне это не подходит, отправить обращение"],
    ["Bəli, müraciət göndər", "Yes, send a request", "Да, отправить обращение"],
    ["Bu kifayətdir", "That's enough", "Этого достаточно"],
    ["Tələbə bileti", "Student ID", "Студенческий билет"],
    ["Oxşar müraciətlər: bir cavab hamısına", "Similar requests: one answer to all", "Похожие обращения: один ответ всем"],
    ["Seçilənlərə cavab göndər", "Send answer to selected", "Ответить выбранным"],
    ["Hamısına gedəcək cavab...", "Answer for all...", "Ответ для всех..."],
    ["Şöbə e-poçtları", "Office emails", "E-mail отделов"],
    ["Saxla", "Save", "Сохранить"],
    ["Saxlanıldı.", "Saved.", "Сохранено."],
    ["Çox tez-tez sorğu göndərirsiniz. Bir dəqiqə gözləyib yenidən cəhd edin.", "You are sending requests too often. Wait a minute and try again.", "Слишком частые запросы. Подождите минуту."],
    ["Parol bərpası hazırda poçtla mümkün deyil. Sənədlər və Müraciətlərlə iş şöbəsinə müraciət edin.", "Password reset by email is not available now. Please contact the Documents and Requests Office.", "Сброс пароля по почте сейчас недоступен. Обратитесь в отдел документов и обращений."],
    ["Bu e-poçtla hesab varsa, ora parolu yeniləmək üçün 6 rəqəmli kod göndərildi.", "If an account exists for this email, a 6-digit reset code was sent.", "Если аккаунт существует, на почту отправлен 6-значный код."],
    // ---- statuslar ----
    ["Qəbul edildi", "Received", "Принято"],
    ["Yönləndirildi", "Routed", "Направлено"],
    ["İcrada", "In progress", "В работе"],
    ["Cavablandı", "Answered", "Отвечено"],
    ["Bağlandı", "Closed", "Закрыто"],
    ["Bağla", "Close", "Закрыть"],
    // ---- kateqoriyalar ----
    ["Təqaüd və ödənişlər", "Scholarships and payments", "Стипендии и оплата"],
    ["Arayış və tələbə bileti", "Certificates and student ID", "Справки и студенческий билет"],
    ["Davamiyyət və qaiblər", "Attendance and absences", "Посещаемость и пропуски"],
    ["İmtahan və akademik məsələlər", "Exams and academic matters", "Экзамены и учебные вопросы"],
    ["LMS və texniki dəstək", "LMS and tech support", "LMS и техподдержка"],
    ["Mübadilə və xaricdə təhsil", "Exchange and study abroad", "Обмен и учёба за рубежом"],
    ["Psixoloji dəstək", "Psychological support", "Психологическая поддержка"],
    ["Elm və innovasiya", "Research and innovation", "Наука и инновации"],
    ["Əcnəbi tələbələr", "International students", "Иностранные студенты"],
    ["Tələbə təşkilatları", "Student organizations", "Студенческие организации"],
    ["Diplom və transkript", "Diploma and transcript", "Диплом и транскрипт"],
    ["Həmkarlar İttifaqı", "Trade union", "Профсоюз"],
    ["Mədəniyyət", "Culture", "Культура"],
    ["İdman", "Sports", "Спорт"],
    ["Karyera", "Careers", "Карьера"],
    ["Digər", "Other", "Другое"],
    ["Yataqxana", "Dormitory", "Общежитие"],
    ["Kitabxana", "Library", "Библиотека"],
    ["Arayış", "Certificate", "Справка"],
    // ---- şöbələr ----
    ["Sənədlər və Müraciətlərlə iş şöbəsi", "Documents and Requests Office", "Отдел работы с документами и обращениями"],
    ["Tədrisin təşkili və idarə olunması Mərkəzi", "Center for Teaching Organization and Management", "Центр организации и управления обучением"],
    ["Təhsil sənədləri və elektron məlumatlar şöbəsi", "Education Documents and Electronic Records Office", "Отдел документов об образовании и электронных данных"],
    ["Elmi fəaliyyətin təşkili və innovasiyalar Mərkəzi", "Center for Research and Innovation", "Центр научной деятельности и инноваций"],
    ["Humanitar məsələlər və gənclər siyasəti şöbəsi", "Humanitarian Affairs and Youth Policy Office", "Отдел гуманитарных вопросов и молодёжной политики"],
    ["İnformasiya Texnologiyaları Mərkəzi", "IT Center", "Центр информационных технологий"],
    ["Karyera və Məzunlarla İş Mərkəzi", "Career and Alumni Center", "Центр карьеры и выпускников"],
    ["Tələbə Həmkarlar İttifaqı Komitəsi", "Student Trade Union Committee", "Студенческий профсоюзный комитет"],
    ["Xarici tələbələrlə iş şöbəsi", "International Students Office", "Отдел по работе с иностранными студентами"],
    ["Beynəlxalq əlaqələr şöbəsi", "International Relations Office", "Отдел международных связей"],
    ["Mədəniyyət-yaradıcılıq Mərkəzi", "Culture and Creativity Center", "Центр культуры и творчества"],
    ["Psixoloji yardım sektoru", "Psychological Support Unit", "Сектор психологической помощи"],
    ["İdman-sağlamlıq mərkəzi", "Sports and Health Center", "Спортивно-оздоровительный центр"],
    ["Tələbə şəhərciyi", "Student Campus (Dormitory)", "Студенческий городок (общежитие)"],
    ["Maliyyə şöbəsi", "Finance Office", "Финансовый отдел"],
    ["Elmi Kitabxana", "Scientific Library", "Научная библиотека"],
    ["fakültəsi (dekanlıq)", "Faculty (Dean's Office)", "факультет (деканат)"],
    ["Dekanlıq", "Dean's Office", "Деканат"],
    // ---- ümumi xətalar ----
    ["Serverlə əlaqə qurulmadı. İnternetinizi yoxlayıb yenidən cəhd edin", "Could not reach the server. Check your connection and try again", "Нет связи с сервером. Проверьте интернет и повторите"],
    ["Sessiyanın vaxtı bitib. Yenidən daxil olun", "Your session expired. Please sign in again", "Сессия истекла. Войдите снова"],
    ["Gözlənilməz xəta baş verdi", "An unexpected error occurred", "Произошла непредвиденная ошибка"],
    ["Serverdə xəta baş verdi. Bir az sonra yenidən cəhd edin", "Server error. Please try again later", "Ошибка сервера. Попробуйте позже"],
    ["Xəta baş verdi", "An error occurred", "Произошла ошибка"],
    ["E-poçt və ya parol yanlışdır", "Wrong email or password", "Неверный e-mail или пароль"],
    // ---- izləmə tarixçəsi (sistem qeydləri) ----
    ["AI tərəfindən avtomatik yönləndirildi", "Automatically routed by AI", "Автоматически направлено ИИ"],
    ["tələbənin öz fakültəsinin dekanlığına", "to the student's own faculty dean's office", "в деканат факультета студента"],
    ["Məxfi müraciət birbaşa psixoloji yardım sektoruna göndərildi", "Confidential request sent directly to the psychological support unit", "Конфиденциальное обращение направлено в службу психологической помощи"],
    ["ümumi qəbula göndərildi", "sent to general intake", "направлено в общий приём"],
    ["Tələbə müraciəti təsdiqlədi", "Student confirmed the request", "Студент подтвердил обращение"],
    ["Cavab göndərildi", "Answer sent", "Ответ отправлен"],
    ["AI əmin deyil", "AI is not sure", "ИИ не уверен"],
    ["əminlik", "confidence", "уверенность"],
    ["Davam edir", "In progress", "Выполняется"],
    ["Sistem", "System", "Система"],
    ["Şöbə", "Office", "Отдел"],
    // ---- fakültələr ----
    ["Tətbiqi riyaziyyat və kibernetika", "Applied Mathematics and Cybernetics", "Прикладная математика и кибернетика"],
    ["Beynəlxalq münasibətlər və iqtisadiyyat", "International Relations and Economics", "Международные отношения и экономика"],
    ["İnformasiya və sənəd menecmenti", "Information and Document Management", "Информационный и документный менеджмент"],
    ["Sosial elmlər və psixologiya", "Social Sciences and Psychology", "Социальные науки и психология"],
    ["Ekologiya və torpaqşünaslıq", "Ecology and Soil Science", "Экология и почвоведение"],
    ["Mexanika-riyaziyyat", "Mechanics and Mathematics", "Механико-математический"],
    ["Jurnalistika", "Journalism", "Журналистика"], ["Şərqşünaslıq", "Oriental Studies", "Востоковедение"],
    ["Biologiya", "Biology", "Биология"], ["Coğrafiya", "Geography", "География"], ["Filologiya", "Philology", "Филология"],
    ["Fizika", "Physics", "Физика"], ["Geologiya", "Geology", "Геология"], ["Hüquq", "Law", "Право"],
    ["Kimya", "Chemistry", "Химия"], ["Tarix", "History", "История"],
    // ---- aylar ----
    ["yanvar", "January", "января"], ["fevral", "February", "февраля"], ["mart", "March", "марта"],
    ["aprel", "April", "апреля"], ["iyun", "June", "июня"], ["iyul", "July", "июля"], ["avqust", "August", "августа"],
    ["sentyabr", "September", "сентября"], ["oktyabr", "October", "октября"], ["noyabr", "November", "ноября"],
    ["dekabr", "December", "декабря"],
    ["Yan", "Jan", "янв"], ["Fev", "Feb", "фев"], ["Avq", "Aug", "авг"], ["Sen", "Sep", "сен"], ["Okt", "Oct", "окт"],
    ["Noy", "Nov", "ноя"], ["Dek", "Dec", "дек"], ["İyn", "Jun", "июн"], ["İyl", "Jul", "июл"],
  ];
  const LANGS = { az: 0, en: 1, ru: 2 };
  let lang = "az";
  try { lang = localStorage.getItem("lang") || "az"; } catch (e) {}   // standart: Azərbaycan dili
  if (!(lang in LANGS)) lang = "az";

  const exact = new Map(), phrases = [];
  for (const row of T) { exact.set(row[0], row); if (row[0].length >= 3) phrases.push(row); }
  phrases.sort((a, b) => b[0].length - a[0].length);
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  // söz sərhədi: yalnız tam sözlər əvəz olunsun ("Mart" → "Martın" içində yox)
  const L = "a-zA-ZəğıöüşçƏĞİÖÜŞÇа-яА-ЯёЁ";
  const rx = phrases.map((r) => [new RegExp(`(^|[^${L}])${esc(r[0])}(?![${L}])`, "g"), r]);

  function tr(s) {
    if (lang === "az" || !s || !s.trim()) return s;
    const i = LANGS[lang], key = s.trim();
    const hit = exact.get(key);
    if (hit) return s.replace(key, hit[i]);
    if (!/[əğıöüşçƏĞİÖÜŞÇ]|[A-Za-z]{3}/.test(s)) return s;
    let out = s;
    for (const [re, row] of rx) if (out.includes(row[0])) out = out.replace(re, (m, p) => p + row[i]);
    return out;
  }
  const ATTRS = ["placeholder", "aria-label", "title"];
  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "CODE", "INPUT"]);
  const ORIG = new WeakMap();      // qovşağın orijinal (AZ) mətni: dili dəyişəndə yenidən tərcümə üçün
  function walk(root) {
    if (root.nodeType === 3) return node(root);
    if (root.nodeType === 1) {      // sonradan yaranan dil seçicisi (başlıq) cari dili göstərsin
      if (root.matches?.(".lang-sel")) root.value = lang;
      root.querySelectorAll?.(".lang-sel").forEach((x) => { x.value = lang; });
    }
    if (root.nodeType !== 1) return;
    if (/^(INPUT|TEXTAREA)$/.test(root.tagName)) return attrs(root);     // placeholder tərcümə olunur, dəyər yox
    if (SKIP.has(root.tagName) || root.closest?.("[data-noi18n]")) return;
    root.querySelectorAll("input[placeholder],textarea[placeholder],input[aria-label],textarea[aria-label]").forEach((el) => {
      if (!el.closest("[data-noi18n]")) attrs(el);
    });
    attrs(root);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, {
      acceptNode: (n) => (n.nodeType === 1 && (SKIP.has(n.tagName) || n.hasAttribute("data-noi18n")))
        ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    let n;
    while ((n = w.nextNode())) {
      if (n.nodeType === 3) node(n);
      else attrs(n);
    }
  }
  // atributun orijinalı data-i18n-<ad> atributunda saxlanır
  function attrs(el) {
    for (const a of ATTRS) if (el.hasAttribute(a)) {
      const k = "data-i18n-" + a;
      if (!el.hasAttribute(k)) el.setAttribute(k, el.getAttribute(a));
      el.setAttribute(a, tr(el.getAttribute(k)));
    }
  }
  let busy = false;
  function node(t) {
    if (t.parentElement && (SKIP.has(t.parentElement.tagName) || t.parentElement.closest("[data-noi18n]"))) return;
    let src = ORIG.get(t);
    if (src === undefined || (t.nodeValue !== src && t.nodeValue !== tr(src))) { src = t.nodeValue; ORIG.set(t, src); }
    const v = tr(src);
    if (t.nodeValue !== v) t.nodeValue = v;
  }
  const obs = new MutationObserver((muts) => {
    if (busy || lang === "az") return;
    busy = true;
    for (const m of muts) {
      if (m.type === "characterData") node(m.target);
      else m.addedNodes.forEach(walk);
    }
    busy = false;
  });
  function apply() {
    document.documentElement.lang = lang;
    busy = true; walk(document.body); busy = false;
    document.querySelectorAll(".lang-sel").forEach((s) => { s.value = lang; });
  }
  function setLang(l) {
    if (!(l in LANGS)) return;
    const was = lang;
    lang = l;
    try { localStorage.setItem("lang", l); } catch (e) {}
    if (was !== "az" && l !== was) {      // əvvəlki tərcüməni geri qaytar, sonra yenisini tətbiq et
      busy = true;
      const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      let n;
      while ((n = w.nextNode())) { const o = ORIG.get(n); if (o !== undefined) n.nodeValue = o; }
      document.querySelectorAll("[data-i18n-placeholder],[data-i18n-aria-label],[data-i18n-title]").forEach((el) => {
        for (const a of ATTRS) { const k = "data-i18n-" + a; if (el.hasAttribute(k)) el.setAttribute(a, el.getAttribute(k)); }
      });
      busy = false;
    }
    apply();
  }
  window.I18N = { t: tr, setLang, get lang() { return lang; } };
  document.addEventListener("DOMContentLoaded", () => {
    apply();
    obs.observe(document.body, { childList: true, subtree: true, characterData: true });
    document.addEventListener("change", (e) => { if (e.target.classList?.contains("lang-sel")) setLang(e.target.value); });
  });
})();
