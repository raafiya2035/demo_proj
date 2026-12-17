from django.shortcuts import render
def home(request):
    return render(request,'nodes/home.html',{'title':'nodes app'})
