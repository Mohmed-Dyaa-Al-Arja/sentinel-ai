// Guided tour content, per screen. Each step points at a real control on the page
// (a selector, with `main` as the fallback) and explains it in the user's language.

export type TourStep = { selector: string; title: { en: string; ar: string }; body: { en: string; ar: string } }

export const TOURS: Record<string, TourStep[]> = {
  dashboard: [
    { selector: 'main h1', title: { en: 'This is your dashboard', ar: 'هذه لوحة التحكم' },
      body: { en: 'Risk score, open findings and recent scans for everything you own. Start here each morning.', ar: 'درجة الخطر والنتائج المفتوحة وأحدث الفحوص لكل ما تملك. ابدأ من هنا كل صباح.' } },
    { selector: 'a[href="/projects"]', title: { en: 'Projects hold your code', ar: 'المشاريع تحتوي كودك' },
      body: { en: 'Upload a zip of a repository once, then scan it as often as you like.', ar: 'ارفع ملف zip للمستودع مرة واحدة، ثم افحصه كما تشاء.' } },
    { selector: 'a[href="/scans"]', title: { en: 'Scans are the runs', ar: 'الفحوص هي عمليات التشغيل' },
      body: { en: 'Every scan shows its tools live, and you can cancel one at any moment.', ar: 'كل فحص يعرض أدواته مباشرة، ويمكنك إلغاؤه في أي لحظة.' } },
    { selector: 'a[href="/findings"]', title: { en: 'Findings are what matters', ar: 'النتائج هي الأهم' },
      body: { en: 'Filter by severity, read the fix, and change the status as you work through them.', ar: 'صفِّ حسب الخطورة، اقرأ طريقة الإصلاح، وغيّر الحالة أثناء العمل.' } },
    { selector: '[data-tour="assistant"]', title: { en: 'Ask me anything', ar: 'اسألني أي شيء' },
      body: { en: 'This button opens the assistant. It answers how the product works, in your language.', ar: 'هذا الزر يفتح المساعد. يجيب عن طريقة عمل المنتج بلغتك.' } },
  ],
  projects: [
    { selector: 'main h1', title: { en: 'Projects', ar: 'المشاريع' },
      body: { en: 'One card per project with its latest scan and findings count.', ar: 'بطاقة لكل مشروع مع آخر فحص وعدد النتائج.' } },
    { selector: '[data-tour="upload"]', title: { en: 'Upload your code', ar: 'ارفع كودك' },
      body: { en: 'Press Upload project and pick a .zip of the source. Nothing is executed: the files are only read and analysed.', ar: 'اضغط رفع مشروع واختر ملف .zip للكود. لا يتم تنفيذ أي شيء: تُقرأ الملفات وتُحلَّل فقط.' } },
  ],
  scans: [
    { selector: 'main h1', title: { en: 'Scan history', ar: 'سجل الفحوص' },
      body: { en: 'Every run, newest first, with its status and finding count. Click a row to open it.', ar: 'كل عملية تشغيل، الأحدث أولاً، مع الحالة وعدد النتائج. اضغط أي صف لفتحه.' } },
  ],
  scan: [
    { selector: 'main h1', title: { en: 'A scan in progress', ar: 'فحص قيد التنفيذ' },
      body: { en: 'The steps show which stage is running right now: profile, plan, tools, normalize, risk, recommendations.', ar: 'الخطوات تُظهر المرحلة الجارية الآن: الملف، الخطة، الأدوات، التوحيد، الخطر، التوصيات.' } },
    { selector: '[data-tour="cancel"]', title: { en: 'You can stop it', ar: 'يمكنك إيقافه' },
      body: { en: 'Cancel stops the tool that is running immediately and keeps the findings collected so far.', ar: 'إلغاء يوقف الأداة الجارية فوراً ويحفظ النتائج التي جُمعت حتى الآن.' } },
  ],
  findings: [
    { selector: 'main h1', title: { en: 'Findings', ar: 'النتائج' },
      body: { en: 'Everything found across your projects, with severity, tool and status filters.', ar: 'كل ما وُجد في مشاريعك، مع تصفية حسب الخطورة والأداة والحالة.' } },
  ],
  reports: [
    { selector: 'main h1', title: { en: 'Reports', ar: 'التقارير' },
      body: { en: 'One report per finished scan, exportable as PDF or JSON.', ar: 'تقرير لكل فحص منتهٍ، قابل للتصدير PDF أو JSON.' } },
  ],
  members: [
    { selector: 'main h1', title: { en: 'Members', ar: 'الأعضاء' },
      body: { en: 'Everyone with an account here, their role, when they joined and when they were last active.', ar: 'كل من لديه حساب هنا، ودوره، وتاريخ انضمامه، وآخر نشاط له.' } },
  ],
  admin: [
    { selector: 'main h1', title: { en: 'The admin area', ar: 'منطقة الإدارة' },
      body: { en: 'Only owners and admins see this page: every account, its activity and the audit log.', ar: 'المالك والمشرفون فقط يرون هذه الصفحة: كل حساب ونشاطه وسجل التدقيق.' } },
    { selector: '[data-tour="audit"]', title: { en: 'The audit log', ar: 'سجل التدقيق' },
      body: { en: 'Logins, uploads, scans, exports and permission changes, with who did it, when, and from where.', ar: 'الدخول والرفع والفحوص والتصدير وتغيير الصلاحيات، مع من فعلها ومتى ومن أين.' } },
  ],
  settings: [
    { selector: 'main h1', title: { en: 'Settings', ar: 'الإعدادات' },
      body: { en: 'Your own LLM key lives here, encrypted, used only for your scans and the assistant.', ar: 'مفتاح الذكاء الاصطناعي الخاص بك هنا، مشفَّراً، ويُستخدم فقط لفحوصك وللمساعد.' } },
  ],
  status: [
    { selector: 'main h1', title: { en: 'System status', ar: 'حالة النظام' },
      body: { en: 'Live health of the database, the agent and each scanning tool.', ar: 'حالة قاعدة البيانات والوكيل وكل أداة فحص مباشرة.' } },
  ],
}
