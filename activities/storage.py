"""Yuklangan fayllarni ma'lumotlar bazasida saqlash.

Render'ning bepul tarifida disk yo'q: serverga yozilgan fayllar har qayta ishga tushishda
(15 daqiqa jimlikdan keyin ham) o'chib ketadi. Bu storage fayllarni PostgreSQL'dagi
`StoredFile` jadvalida saqlaydi. Yoqish: FILE_STORAGE=db muhit o'zgaruvchisi.

Fayllar baribir ochiq URL orqali berilmaydi — ular ruxsat tekshiruvchi view'lar
(activities:activity_file, accounts:user_photo) orqali o'qiladi.
"""
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils import timezone
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseStorage(Storage):
    def _model(self):
        from .models import StoredFile  # app registry tayyor bo'lgandan keyin import

        return StoredFile

    def _open(self, name, mode="rb"):
        try:
            obj = self._model().objects.only("content").get(name=name)
        except self._model().DoesNotExist:
            raise FileNotFoundError(name)
        return ContentFile(bytes(obj.content), name=name)

    def _save(self, name, content):
        if hasattr(content, "seek"):
            content.seek(0)
        data = b"".join(content.chunks()) if hasattr(content, "chunks") else content.read()
        self._model().objects.create(name=name, content=data, size=len(data))
        return name

    def exists(self, name):
        return self._model().objects.filter(name=name).exists()

    def delete(self, name):
        self._model().objects.filter(name=name).delete()

    def size(self, name):
        obj = self._model().objects.filter(name=name).only("size").first()
        if obj is None:
            raise FileNotFoundError(name)
        return obj.size

    def get_modified_time(self, name):
        obj = self._model().objects.filter(name=name).only("created_at").first()
        if obj is None:
            raise FileNotFoundError(name)
        return obj.created_at if timezone.is_aware(obj.created_at) else timezone.make_aware(obj.created_at)

    get_created_time = get_modified_time

    def listdir(self, path):
        prefix = path.rstrip("/") + "/" if path else ""
        dirs, files = set(), []
        for n in self._model().objects.filter(name__startswith=prefix).values_list("name", flat=True):
            rest = n[len(prefix):]
            if "/" in rest:
                dirs.add(rest.split("/", 1)[0])
            else:
                files.append(rest)
        return sorted(dirs), sorted(files)

    def url(self, name):
        # Ochiq URL yo'q; fayllar faqat ruxsat tekshiruvchi view orqali beriladi.
        return "#"
