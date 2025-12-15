from django.shortcuts import render

# Create your views here.
# UserDashboardView
from django.views import View
class UserDashboardView(View):
    template_name = "user/dashboard.html"

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name)
