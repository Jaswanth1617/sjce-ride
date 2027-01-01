"use strict";
// Only translate interface copy. Keep option values, account IDs and typed fields intact.
const tamilCopy = new Map(Object.entries({
  "Select another route first.":"முதலில் வேறு வழியைத் தேர்ந்தெடுக்கவும்.","Deselect a route first.":"முதலில் ஒரு வழியை நீக்கவும்.",
  "Choose route":"வழித்தடம் தேர்வு",
  "Support":"உதவி","Calendar":"நாட்காட்டி","Transport office":"போக்குவரத்து அலுவலகம்",
  "Trip timing may change.":"பயண நேரம் மாறலாம்.","Your ride has an update. Open SJCE Ride for details.":"பயணத் தகவலுக்கு SJCE Ride-ஐத் திறக்கவும்.",
  "Check your trip for updates.":"புதிய பயண விவரங்களைப் பார்க்கவும்.",
  "Approved · Active":"அனுமதி கிடைத்தது · செயல்பாட்டில்","Approved · Scheduled":"அனுமதி கிடைத்தது · திட்டமிடப்பட்டது",
  "Enable live GPS tracking":"GPS இருப்பிடத்தை இயக்கு","Step 2 of 2":"படி 2 / 2",
  "Accurate stop distance":"நிறுத்தத்தின் தூரம்","2-stop arrival alarms":"இரண்டு நிறுத்தங்களுக்கு முன் அறிவிப்பு",
  "Location is optional. Riders can see their own position on the map. Drivers can share bus GPS during a trip.":"இருப்பிடப் பகிர்வு விருப்பமானது. பயணிகள் தங்கள் இருப்பிடத்தைப் பார்க்கலாம். ஓட்டுநர்கள் பயணத்தின் போது GPS பகிரலாம்.",
  "Your position stays on this device unless you share GPS as the driver.":"ஓட்டுநராக GPS பகிர்ந்தால் மட்டும் இருப்பிடம் அனுப்பப்படும்.",
  "Get a timely heads-up before boarding so you never miss your morning pickup.":"காலைப் பேருந்து வருவதற்கு முன் அறிவிப்பு பெறுங்கள்.",
  "Your session expired. Please sign in again.":"உங்கள் அமர்வு முடிந்தது. மீண்டும் உள்நுழையவும்.",
  "Allow site storage or open this link in your browser to sign in.":"உள்நுழையத் தளச் சேமிப்பை அனுமதிக்கவும் அல்லது இந்த இணைப்பை உலாவியில் திறக்கவும்.",
  "Unable to open this page":"இந்தப் பக்கத்தைத் திறக்க முடியவில்லை",
  "Check your connection and try again.":"இணைய இணைப்பைச் சரிபார்த்து மீண்டும் முயலவும்.",
  "Try again":"மீண்டும் முயலவும்",
  "Back to sign in":"உள்நுழைவுக்குத் திரும்பு",
  "Language and GPS":"மொழி மற்றும் GPS",
  "Student":"மாணவர்", "Driver":"ஓட்டுநர்", "Teacher":"ஆசிரியர்",
  "Student Sign In":"மாணவர் உள்நுழைவு", "Teacher Sign In":"ஆசிரியர் உள்நுழைவு",
  "Driver Sign In":"ஓட்டுநர் உள்நுழைவு", "Sign In":"உள்நுழைக", "Sign in":"உள்நுழைக",
  "Your campus journey,":"உங்கள் கல்லூரிப் பயணம்", "simplified.":"இனி எளிது.",
  "Sign in with your college transport record to track your bus and confirm daily pickup.":"பேருந்தின் இருப்பிடத்தைப் பார்க்கவும் பயணத்தை உறுதிசெய்யவும் உள்நுழையுங்கள்.",
  "Register Number":"பதிவு எண்", "Register number":"பதிவு எண்","Teacher ID":"ஆசிரியர் எண்",
  "Phone number":"கைபேசி எண்","Enter your phone number":"கைபேசி எண்ணை உள்ளிடவும்",
  "Password":"கடவுச்சொல்","Enter password":"கடவுச்சொல்லை உள்ளிடவும்",
  "Forgot Password?":"கடவுச்சொல் மறந்ததா?", "Password help":"கடவுச்சொல் உதவி",
  "Contact the college transport office to verify your identity and request a password reset.":"கடவுச்சொல்லை மீட்டமைக்கக் கல்லூரி போக்குவரத்து அலுவலகத்தைத் தொடர்புகொள்ளவும்.",
  "Enter your register number":"பதிவு எண்ணை உள்ளிடவும்", "Enter your teacher ID":"ஆசிரியர் எண்ணை உள்ளிடவும்",
  "Enter your teacher id":"ஆசிரியர் எண்ணை உள்ளிடவும்","New user?":"புதிய பயனரா?", "Register":"பதிவு செய்க",
  "New user? Register":"புதிய பயனரா? பதிவு செய்க","Admin":"நிர்வாகம்","Language":"மொழி",
  "Check your role, ID and password.":"பயனர் வகை, எண், கடவுச்சொல்லைச் சரிபார்க்கவும்.",
  "Create your account":"புதிய கணக்கு","Use the details on your college transport record.":"கல்லூரி போக்குவரத்துப் பதிவில் உள்ள விவரங்களை உள்ளிடவும்.",
  "College-registered phone number":"கல்லூரியில் பதிவு செய்த கைபேசி எண்",
  "10-digit mobile number":"10 இலக்க கைபேசி எண்","Create password":"கடவுச்சொல்லை உருவாக்கவும்",
  "At least 15 characters":"குறைந்தது 15 எழுத்துகள்","Confirm password":"கடவுச்சொல்லை உறுதிசெய்க",
  "Re-enter your password":"மீண்டும் உள்ளிடவும்","Get OTP":"OTP பெறுக","One-time password":"ஒருமுறை கடவுச்சொல்",
  "Verify OTP":"OTP சரிபார்க்கவும்","Verify your number":"கைபேசி எண்ணைச் சரிபார்க்கவும்",
  "Bus routes & timings":"வழித்தடங்கள் மற்றும் நேரங்கள்",
  "College activation link":"கல்லூரி வழங்கிய செயல்படுத்தும் இணைப்பு",
  "Paste your private link":"உங்கள் தனிப்பட்ட இணைப்பை ஒட்டவும்",
  "Continue":"தொடரவும்","Activate account":"கணக்கைச் செயல்படுத்துக",
  "Ask the transport office for your private activation link. It works once within 24 hours.":"போக்குவரத்து அலுவலகத்தில் உங்கள் தனிப்பட்ட இணைப்பைப் பெறவும். அதை 24 மணி நேரத்திற்குள் ஒரு முறை பயன்படுத்தலாம்.",
  "Paste the full activation link from the transport office.":"போக்குவரத்து அலுவலகம் வழங்கிய முழு இணைப்பையும் ஒட்டவும்.",
  "Check your role, ID and activation link.":"உங்கள் பங்கு, அடையாள எண் மற்றும் இணைப்பைச் சரிபார்க்கவும்.",
  "This activation link has expired or was already used. Contact the transport office.":"இந்த இணைப்பு காலாவதியானது அல்லது பயன்படுத்தப்பட்டது. போக்குவரத்து அலுவலகத்தைத் தொடர்பு கொள்ளவும்.",
  "Account activated. Sign in with your new password.":"கணக்கு செயல்படுத்தப்பட்டது. புதிய கடவுச்சொல்லுடன் உள்நுழையவும்.",
  "Preview OTP · No SMS sent":"சோதனை OTP · குறுஞ்செய்தி அனுப்பப்படவில்லை",
  "Edit details":"திருத்துக","Get new OTP":"புதிய OTP பெறுக","Restart registration":"மீண்டும் பதிவு செய்க",
  "Already registered?":"ஏற்கனவே பதிவு செய்துள்ளீர்களா?", "Choose your language":"மொழியைத் தேர்ந்தெடுக்கவும்",
  "Select Tamil or English for your ride and voice alerts.":"பயண விவரங்களுக்கும் குரல் அறிவிப்புகளுக்கும் தமிழ் அல்லது ஆங்கிலத்தைத் தேர்ந்தெடுக்கவும்.",
  "Enter SJCE Ride":"தொடரவும்","Passwords must match.":"கடவுச்சொற்கள் பொருந்த வேண்டும்.",
  "Check the role, ID and college phone number. If already registered, sign in.":"பயனர் வகை, எண் மற்றும் கல்லூரியில் பதிவு செய்த கைபேசி எண்ணைச் சரிபார்க்கவும். ஏற்கனவே பதிவு செய்திருந்தால் உள்நுழைக.",
  "This request expired. Start registration again.":"காலாவதியானது. மீண்டும் பதிவு செய்யவும்.",
  "Incorrect code. Try again.":"தவறான OTP. மீண்டும் முயலவும்.", "Request a new code.":"புதிய OTP பெறவும்.",
  "Notifications":"அறிவிப்புகள்","No notifications yet.":"அறிவிப்புகள் இல்லை.","Close":"மூடுக",
  "Online map":"இணைய வரைபடம்", "Local map":"உள்ளூர் வரைபடம்","Expand map":"பெரிதாக்கு",
  "Scheduled route":"திட்டமிட்ட பயணம்","Estimated arrival":"வரும் நேரம்","Route estimate":"உத்தேச நேரம்",
  "No service":"சேவை இல்லை","No service today":"இன்று சேவை இல்லை","Closed":"மூடப்பட்டது",
  "At your stop":"உங்கள் நிறுத்தத்தில்","Next stop":"அடுத்த நிறுத்தம்","At stop":"நிறுத்தத்தில்",
  "In service":"பயணத்தில்","Trip ended":"பயணம் முடிந்தது","Trip complete":"பயணம் முடிந்தது",
  "Stop passed":"கடந்துவிட்டது","Finished":"முடிந்தது","Passed":"கடந்தது","Arrived":"வந்துவிட்டது","Here":"வந்தது",
  "View pickup request":"கோரிக்கையைப் பார்க்க","Request saved · Tap to review":"கோரிக்கை சேமிக்கப்பட்டது · விவரம் பார்க்க",
  "Confirm boarding on campus for your journey home.":"வீடு செல்ல வளாகத்தில் ஏறுவதை உறுதிசெய்க.",
  "Board at":"ஏறும் இடம்","Boarded":"ஏறியாச்சு","Boarding confirmed":"ஏறியது உறுதியானது",
  "Bus full":"பேருந்து நிரம்பியது","Bus is full":"பேருந்து நிரம்பியது","Boarding closed":"ஏறும் நேரம் முடிந்தது",
  "Not travelling · Change":"பயணம் இல்லை · மாற்றுக","Stop skipped":"நிறுத்தம் தவிர்க்கப்பட்டது",
  "Pickup closed":"ஏறும் நேரம் முடிந்தது","Today's Pickup":"இன்றைய பயணம்","Today's pickup":"இன்றைய பயணம்",
  "Your bus is getting closer!":"பேருந்து அருகில் வருகிறது!","Hold My Place":"எனக்காகக் காத்திருங்கள்",
  "Not Travelling Today":"இன்று பயணம் இல்லை","Not travelling":"பயணம் இல்லை",
  "Press and hold to board at campus.":"வளாகத்தில் ஏறப் பொத்தானை அழுத்திப் பிடிக்கவும்.",
  "Press and hold to confirm your pickup.":"பயணத்தை உறுதிசெய்ய அழுத்திப் பிடிக்கவும்.",
  "Keep pressing to confirm.":"உறுதிசெய்ய அழுத்திப் பிடிக்கவும்.","Not travelling on this trip.":"இந்தப் பயணத்தில் வரவில்லை.",
  "Your bus is here":"பேருந்து வந்துவிட்டது","Pickup requested":"கோரிக்கை பதிவானது",
  "I have boarded":"பேருந்தில் ஏறிவிட்டேன்","Cancel Request":"கோரிக்கையை ரத்து செய்க","Request cancelled":"கோரிக்கை ரத்து செய்யப்பட்டது",
  "Added to your driver’s stop list.":"ஓட்டுநரின் பட்டியலில் சேர்க்கப்பட்டது.",
  "Saved for the driver who starts this trip.":"பயணம் தொடங்கும்போது ஓட்டுநருக்கு அறிவிக்கப்படும்.",
  "Checked in":"வருகை பதிவானது","I’m at the boarding point":"ஏறும் இடத்தில் இருக்கிறேன்",
  "At your boarding point?":"ஏறும் இடத்தில் உள்ளீர்களா?",
  "Check your distance once, within 150 m of your stop. The server saves the result and discards your coordinates. You can also check in manually.":"நிறுத்தத்திலிருந்து 150 மீட்டருக்குள் உள்ளீர்களா என்பதை ஒருமுறை சரிபார்ப்போம். முடிவு மட்டும் சேமிக்கப்படும். நீங்களே வருகையை உறுதி செய்யலாம்.",
  "Check my location":"இருப்பிடத்தைச் சரிபார்","Confirm manually":"நானே உறுதி செய்கிறேன்",
  "Checked in for this trip":"வருகை பதிவு செய்யப்பட்டது","Checking your distance…":"தூரம் சரிபார்க்கப்படுகிறது…",
  "Location unavailable. Confirm manually.":"இருப்பிடம் கிடைக்கவில்லை. நீங்களே உறுதி செய்யவும்.",
  "Could not confirm proximity. Move closer or check in manually.":"அருகில் சென்று முயலவும் அல்லது நீங்களே உறுதி செய்யவும்.",
  "Near boarding point":"நிறுத்தத்தின் அருகில்","Manual confirmation":"நேரடி உறுதி",
  "Stay Ready":"தயாராக இருங்கள்","We'll alert you.":"நினைவூட்டுவோம்.","Customize Reminder":"நினைவூட்டலை மாற்றுக",
  "Choose a stop or time reminder for your trip.":"நிறுத்தம் அல்லது நேரப்படி நினைவூட்டலை அமைக்கவும்.",
  "Arrival alerts are on":"அறிவிப்புகள் இயங்குகின்றன","Arrival alerts are off":"அறிவிப்புகள் நிறுத்தப்பட்டுள்ளன",
  "Ride reminders":"பயண நினைவூட்டல்கள்","Arrival alerts":"வருகை அறிவிப்புகள்","Stops away":"நிறுத்தங்கள்",
  "Minutes away":"நிமிடங்கள்","Walk to my stop · minutes":"நடந்து செல்லும் நேரம் · நிமிடங்கள்",
  "Vibration":"அதிர்வு","Test sound":"ஒலியைச் சோதி","Off":"இல்லை","Save reminders":"சேமிக்கவும்",
  "Reminders saved":"நினைவூட்டல்கள் சேமிக்கப்பட்டன","Keep this tab open for in-app alerts.":"அறிவிப்புகளுக்கு இப்பக்கத்தைத் திறந்து வைக்கவும்.",
  "Mon":"தி","Tue":"செ","Wed":"பு","Thu":"வி","Fri":"வெ","Sat":"ச","Sun":"ஞா",
  "College calendar":"கல்லூரி நாட்காட்டி","Regular service":"வழக்கமான சேவை","Today":"இன்று",
  "No buses scheduled":"பேருந்து சேவை இல்லை","No upcoming timetable changes.":"அட்டவணை மாற்றங்கள் இல்லை.",
  "Find my bus":"பேருந்து நிற்கும் இடம்","Parking bay not assigned yet":"நிறுத்துமிடம் இன்னும் ஒதுக்கப்படவில்லை",
  "This is the assigned departure bay. Check the live map for the bus location.":"இது ஒதுக்கப்பட்ட புறப்படும் இடம். பேருந்தின் இருப்பிடத்தை வரைபடத்தில் பார்க்கவும்.",
  "Set walking time for departure guidance":"நடந்து செல்லும் நேரத்தை அமைக்கவும்",
  "How can we help today?":"என்ன உதவி தேவை?","College Transport Desk":"கல்லூரிப் போக்குவரத்து அலுவலகம்",
  "Request a stop change":"நிறுத்த மாற்றம் கோருக","Report an issue":"புகார் அளிக்கவும்",
  "Frequently asked questions":"அடிக்கடி கேட்கப்படும் கேள்விகள்","Can I change my stop?":"நிறுத்தத்தை மாற்ற முடியுமா?",
  "Choose a stop and dates. After approval, your pickup and return stop change for those dates only. Your regular stop returns automatically.":"புதிய நிறுத்தத்தையும் தேதிகளையும் தேர்ந்தெடுக்கவும். ஒப்புதலுக்குப் பின் அத்தேதிகளில் மட்டும் மாற்றம் அமலில் இருக்கும். பின்னர் வழக்கமான நிறுத்தம் தானாகத் திரும்பும்.",
  "How do reminders work?":"நினைவூட்டல்கள் எப்படி இயங்கும்?",
  "Open Reminders on Home. Choose when to hear alerts and test the sound. Keep the tab open unless background notifications are enabled.":"முகப்பில் நினைவூட்டலைத் திறந்து நேரத்தைத் தேர்வுசெய்து ஒலியைச் சோதிக்கவும். பின்னணி அறிவிப்புகள் இல்லையெனில் பக்கத்தைத் திறந்து வைக்கவும்.",
  "Is a seat reserved?":"இருக்கை ஒதுக்கப்படுமா?","A hold tells your driver where to wait. It does not reserve a seat.":"ஓட்டுநர் எங்கு காத்திருக்க வேண்டும் என்பதை கோரிக்கை தெரிவிக்கும். இருக்கைக்கு உத்தரவாதம் இல்லை.",
  "My reports":"என் புகார்கள்","No reports yet.":"புகார்கள் இல்லை.","Change stop":"நிறுத்த மாற்றம்",
  "Change stop":"நிறுத்தத்தை மாற்று",
  "Request another change":"மீண்டும் மாற்றக் கோரவும்",
  "Request admin approval":"நிர்வாகி ஒப்புதலைக் கோரவும்",
  "Stop scheduled":"நிறுத்த மாற்றம் திட்டமிடப்பட்டது",
  "Stop updated":"நிறுத்தம் மாற்றப்பட்டது",
  "Teacher stop update":"ஆசிரியர் நிறுத்த மாற்றம்",
  "Your pass will update on the start date.":"தொடக்க நாளில் உங்கள் பயண அட்டை புதுப்பிக்கப்படும்.",
  "Another change needs admin approval. Your pass stays the same until approval.":"மீண்டும் மாற்ற நிர்வாகி ஒப்புதல் தேவை. அதுவரை உங்கள் பயண அட்டை மாறாது.",
  "Choose a stop and dates. Your pass updates on the start date. Only another change before the end date passes needs admin approval.":"நிறுத்தத்தையும் தேதிகளையும் தேர்வு செய்யவும். தொடக்க நாளில் பயண அட்டை புதுப்பிக்கப்படும். இறுதி நாள் முடியும் முன் மீண்டும் மாற்ற மட்டும் நிர்வாகி ஒப்புதல் தேவை.",
  "No approval needed. The transport office gets a notification. Choose today to update your pass immediately.":"ஒப்புதல் தேவையில்லை. போக்குவரத்து அலுவலகத்திற்கு அறிவிப்பு செல்லும். பயண அட்டை உடனே மாற இன்றைய தேதியைத் தேர்வு செய்யவும்.",
  "Cancel your open pickup before changing today's stop.":"இன்றைய நிறுத்தத்தை மாற்றுவதற்கு முன் காத்திருக்கும் கோரிக்கையை ரத்து செய்யவும்.",
  "Your stop has changed. Reopen Change stop and try again.":"உங்கள் நிறுத்தம் மாறிவிட்டது. நிறுத்தத்தை மாற்று என்பதை மீண்டும் திறந்து முயற்சிக்கவும்.",
  "Trip change":"பயண மாற்றம்","New route":"புதிய வழித்தடம்",
  "Choose a route":"வழித்தடத்தைத் தேர்ந்தெடுக்கவும்","Choose a route first":"முதலில் வழித்தடத்தைத் தேர்ந்தெடுக்கவும்",
  "Enter a reason of up to 800 characters.":"800 எழுத்துகளுக்குள் காரணத்தை உள்ளிடவும்.",
  "These dates overlap another pending or approved stop change.":"இந்த தேதிகளில் ஏற்கனவே ஒரு கோரிக்கை உள்ளது.",
  "Regular stop":"வழக்கமான நிறுத்தம்","New stop":"புதிய நிறுத்தம்","Choose a stop":"நிறுத்தத்தைத் தேர்ந்தெடுக்கவும்",
  "From":"முதல்","Through":"வரை","Reason for trip change":"பயண மாற்றத்திற்கான காரணம்","Send request":"அனுப்புக",
  "Why do you need to change stops?":"மாற்றத்திற்கான காரணம் என்ன?",
  "After approval, your pass, pickup and return will use this stop for the selected dates. Your regular stop returns automatically.":"ஒப்புதலுக்குப் பின் தேர்வு செய்த நாட்களில் அட்டையிலும் இருவழிப் பயணத்திலும் புதிய நிறுத்தம் அமலில் இருக்கும். பின்னர் வழக்கமான நிறுத்தம் தானாகத் திரும்பும்.",
  "Waiting for approval. Check Support → My reports for updates.":"ஒப்புதல் நிலுவையில் உள்ளது. உதவி → என் புகார்கள் பகுதியில் நிலையைப் பார்க்கவும்.",
  "No alternative stops are available. Contact the transport office through Support.":"மாற்று நிறுத்தங்கள் இல்லை. உதவி பகுதியில் அலுவலகத்தைத் தொடர்பு கொள்ளவும்.",
  "Pending approval":"ஒப்புதல் நிலுவையில்","Approved":"அனுமதிக்கப்பட்டது","Declined":"நிராகரிக்கப்பட்டது",
  "Completed":"முடிந்தது","Stop change":"நிறுத்த மாற்றம்","New":"புதியது","In progress":"நடவடிக்கையில்",
  "My Profile":"என் சுயவிவரம்","Sign Out":"வெளியேறு","Faculty member":"ஆசிரியர்","Transport details":"போக்குவரத்து விவரங்கள்",
  "Assigned route":"ஒதுக்கப்பட்ட வழித்தடம்","Stop":"நிறுத்தம்","College":"கல்லூரி","Office":"அலுவலகம்",
  "Temporary through":"மாற்றம் முடியும் நாள்","Pickup details":"பயண விவரம்","No request yet":"கோரிக்கை இல்லை",
  "Towards college":"கல்லூரிக்கு","Towards home":"வீட்டிற்கு","waiting":"காத்திருக்கிறது","boarded":"ஏறியாச்சு",
  "expired":"நேரம் முடிந்தது","cancelled":"ரத்து","skipped":"பயணம் இல்லை","missed":"தவறியது",
  "My bus pass":"என் பயண அட்டை","Bus pass":"பயண அட்டை","Reminders":"நினைவூட்டல்","Route":"வழித்தடம்",
  "Active":"செயலில்","Expired":"காலாவதி","Suspended":"இடைநிறுத்தம்","Valid through":"செல்லுபடியாகும் நாள்",
  "Bus number":"பேருந்து எண்","Boarding stop":"ஏறும் நிறுத்தம்","Awaiting assignment":"ஒதுக்கீடு நிலுவையில்",
  "Stop until":"மாற்றம் முடியும் நாள்","While enrolled":"பதிவு உள்ள வரை","Reconnect to update":"மீண்டும் இணைக்கவும்",
  "This pass is not valid for travel. Contact the transport office through Support.":"இந்த அட்டை செல்லாது. உதவி பகுதியில் அலுவலகத்தைத் தொடர்பு கொள்ளவும்.",
  "Contact transport":"அலுவலகத்தைத் தொடர்பு கொள்க","Emergency & delay":"அவசரம் மற்றும் தாமதம்",
  "Category":"பிரிவு","Details":"விவரங்கள்","Describe the issue":"பிரச்சினையை விவரிக்கவும்",
  "Breakdown":"பேருந்து பழுது","Tyre puncture":"டயர் பஞ்சர்","Accident":"விபத்து",
  "Medical emergency":"மருத்துவ அவசரம்","Delay":"தாமதம்","Road blocked":"சாலைத் தடை",
  "Overcrowding":"அதிக கூட்டம்","Pickup issue":"ஏறும் இடத்தில் சிக்கல்","Safety":"பாதுகாப்பு","Other":"மற்றவை",
  "Estimated delay in minutes (optional)":"தாமதம் நிமிடங்களில் (விருப்பம்)","Minutes":"நிமிடங்கள்",
  "Submit report":"புகாரை அனுப்புக","Call transport office":"அலுவலகத்தை அழைக்கவும்",
  "Your report has been submitted to the transport office.":"புகார் போக்குவரத்து அலுவலகத்தில் பதிவானது.",
  "Reported":"பதிவு செய்யப்பட்டது","Acknowledged":"பெறப்பட்டது","Resolved":"தீர்க்கப்பட்டது",
  "Replacement dispatched":"மாற்றுப் பேருந்து அனுப்பப்பட்டது","Transfer confirmed":"மாற்றம் உறுதியானது",
  "Assistance arranged":"உதவி ஏற்பாடு செய்யப்பட்டது","Office acknowledged":"அலுவலகம் பெற்றது",
  "Incident verified":"சரிபார்க்கப்பட்டது","Replacement requested":"மாற்றுப் பேருந்து கோரப்பட்டது",
  "Help arranged":"உதவி ஏற்பாடு செய்யப்பட்டது","Handover confirmed":"ஒப்படைக்கப்பட்டது","Case closed":"முடிக்கப்பட்டது",
  "Awaiting a confirmed handover":"ஒப்படைப்பு உறுதிக்காகக் காத்திருக்கிறது",
  "Change Bus":"மாற்றுக","Choose bus":"பேருந்தைத் தேர்ந்தெடுக்கவும்","Today's Journey":"இன்றைய பயணம்",
  "Emergency Assistance":"அவசர உதவி","Stop list":"நிறுத்தங்கள்","Stops remaining":"மீதமுள்ள நிறுத்தங்கள்",
  "Waiting Passengers":"காத்திருப்பவர்கள்","Share GPS":"GPS பகிர்க","Stop GPS":"GPS நிறுத்துக",
  "Location unavailable. Use stop controls while parked.":"இருப்பிடம் கிடைக்கவில்லை. பேருந்தை நிறுத்திய பின் கட்டுப்பாடுகளைப் பயன்படுத்தவும்.",
  "Bus capacity":"இடவசதி","Seats available":"இருக்கைகள் உள்ளன","Standing only":"நிற்க மட்டும் இடம்",
  "Full":"நிரம்பியது","No requests":"கோரிக்கைகள் இல்லை","Available":"கிடைக்கிறது","Covered":"ஒதுக்கப்பட்டது",
  "Selected":"தேர்வானது","Select":"தேர்வு","Select Your Route":"வழித்தடம் தேர்வு","CONFIRM & START TRIP":"உறுதிசெய்து தொடங்கு",
  "Choose up to two routes. Tap a selected route to remove it.":"இரண்டு வழித்தடங்கள் வரை தேர்வு செய்யலாம். நீக்க மீண்டும் தொடவும்.",
  "Slot already covered. Choose another route.":"மற்றொரு வழித்தடத்தைத் தேர்ந்தெடுக்கவும்.",
  "TRIP COMPLETED":"பயணம் முடிந்தது","Final check":"இறுதிச் சரிபார்ப்பு","You have reached":"வந்தடைந்த இடம்",
  "Arrival Time":"வந்த நேரம்","Stops Covered":"கடந்த நிறுத்தங்கள்","CONFIRM BUS IS EMPTY":"பேருந்து காலி என உறுதிசெய்க",
  "END TRIP":"பயணத்தை முடிக்கவும்","Please confirm the bus is empty before ending the trip.":"முடிக்கும் முன் யாரும் பேருந்தில் இல்லை என உறுதிசெய்யவும்.",
  "Enable background notifications":"பின்னணி அறிவிப்புகளை இயக்கு","Turn off background notifications":"பின்னணி அறிவிப்புகளை நிறுத்து",
  "Connection lost · Last update only":"இணைப்பு இல்லை · கடைசித் தகவல் மட்டும்",
  "Server unavailable. Check the connection and try again.":"இணைப்பைச் சரிபார்த்து மீண்டும் முயலவும்.",
  "My Reminders":"நினைவூட்டல்கள்","Arrival Alarm":"வருகை எச்சரிக்கை","Reminder Rules":"அமைப்புகள்",
  "I'm Ready":"தயாராக உள்ளேன்","View Live Map":"வரைபடம்","Dismiss Alarm":"நிறுத்து",
  "Enable Arrival Alarm":"வருகை எச்சரிக்கையை இயக்கு","Active Weekdays":"பயண நாட்கள்","Test Alarm Sound":"ஒலியைச் சோதி",
  "Trigger Distance or Time":"தூரம் அல்லது நேரம்","Skip":"தவிர்க்கவும்","Continue to GPS Setup":"GPS அமைப்புக்குச் செல்லவும்",
  "Allow Location Access":"இருப்பிட அனுமதி","Not now, continue to Sign In":"பிறகு, இப்போது உள்நுழைக"
}));

function tamilText(source) {
  if (!source || typeof source !== "string") return source;
  const key = source.trim();
  if (tamilCopy.has(key)) return source.replace(key, tamilCopy.get(key));
  const patterns = [
    [/^Step (\d) of ([23])$/, "படி $1 / $2"],
    [/^New OTP in (\d+)s$/, "புதிய OTP பெற $1 வினாடிகள்"],
    [/^Enter the six-digit code for the number ending in (\d+)\. It expires in five minutes\.$/, "$1 என முடியும் எண்ணுக்கான ஆறு இலக்க OTP-ஐ ஐந்து நிமிடங்களுக்குள் உள்ளிடவும்."],
    [/^(\d+) days? · Pickup and return · IST$/, "$1 நாட்கள் · இருவழிப் பயணம் · IST"],
    [/^(\d+) stops? away$/, "$1 நிறுத்தங்கள் உள்ளன"],
    [/^(\d+) stops left$/, "மீதம் $1 நிறுத்தங்கள்"],
    [/^(~?\d+) min$/, "$1 நிமிடம்"], [/^(\d+) min before$/, "$1 நிமிடங்களுக்கு முன்"],
    [/^(\d+) students?$/, "$1 மாணவர்"], [/^(\d+) teachers?$/, "$1 ஆசிரியர்"],
    [/^GPS · (\d+)s ago$/, "GPS · $1 வினாடிகள் முன்பு"],
    [/^Request order #(\d+) · A seat is not guaranteed\.$/, "வரிசை எண் $1 · இருக்கைக்கு உத்தரவாதம் இல்லை."],
    [/^Report #(\d+)$/, "புகார் எண் $1"], [/^Request #(\d+)$/, "கோரிக்கை எண் $1"],
    [/^BUS NO\. (.+)$/, "பேருந்து $1"], [/^Bus (\S+)$/, "பேருந்து $1"],
    [/^Route (\S+)$/, "வழித்தடம் $1"], [/^Reporting by (.+)$/, "வருகை நேரம் $1"],
    [/^Report by (.+)$/, "வருகை நேரம் $1"], [/^To college (.+)$/, "கல்லூரிக்கு $1"],
    [/^Return (.+)$/, "வீட்டிற்கு $1"], [/^Board at (.+)$/, "ஏறும் இடம் $1"],
    [/^(.+) capacity$/, "கொள்ளளவு $1"], [/^(.+) Pass$/, (_, x) => "பயண அட்டை · " + tamilText(x)],
    [/^(.+) • Are you travelling today\?$/, (_, x) => localStop(x) + " • இன்று வருகிறீர்களா?"],
    [/^(.+) is two stops away\.$/, "$1 இன்னும் இரண்டு நிறுத்தங்களில் வரும்."],
    [/^(.+) • Not travelling$/, "$1 • பயணம் இல்லை"],
    [/^Bus (\S+) has started towards (college|home)\.$/, (_, b, d) => "பேருந்து " + b + (d === "college" ? " கல்லூரிக்குப்" : " வீட்டிற்குப்") + " புறப்பட்டது."],
    [/^Bus (\S+) is at (.+)\.$/, (_, b, stop) => "பேருந்து " + b + " " + localStop(stop) + " வந்துவிட்டது."],
    [/^Bus (\S+) · Leave for (.+) now\. About (\d+) min to arrival\.$/, (_, b, stop, min) => localStop(stop) + " செல்ல இப்போது புறப்படுங்கள். பேருந்து " + b + " சுமார் " + min + " நிமிடங்களில் வரும்."],
    [/^Bus (\S+) • (.+) is (next stop|\d+ stops? away)\. About (\d+) min\.$/, (_, b, stop, dist, min) => "பேருந்து " + b + " • " + localStop(stop) + " · " + (dist === "next stop" ? "அடுத்த நிறுத்தம்" : tamilText(dist)) + ". சுமார் " + min + " நிமிடங்கள்."],
    [/^Bus (\S+) • (.+) reported\. (.+)$/, (_, b, kind, tail) => "பேருந்து " + b + " • " + tamilText(kind) + " பதிவானது. " + tamilText(tail)],
    [/^Estimated delay (\d+) min\.$/, "தாமதம் சுமார் $1 நிமிடங்கள்."],
    [/^Trip timing may change\.$/, "பயண நேரம் மாறலாம்."],
  ];
  for (const [re, value] of patterns) if (re.test(key)) return key.replace(re, value);
  if (key.includes(" · ")) return key.split(" · ").map(tamilText).join(" · ");
  if (key.includes(" • ")) return key.split(" • ").map(tamilText).join(" • ");
  if (typeof STOP_LOCAL !== "undefined" && Object.prototype.hasOwnProperty.call(STOP_LOCAL.ta, key)) return STOP_LOCAL.ta[key];
  return source;
}

// Translate the original static templates and newly rendered panels, without
// replacing DOM elements, losing focus, or changing event bindings.
const originalLabels = new WeakMap();
function translatePanel(panel) {
  const tamil = appLang() === "ta";
  if (!tamil && !panel.dataset.translated) return;
  if (tamil) panel.dataset.translated = "true";
  else delete panel.dataset.translated;
  const nodes = document.createTreeWalker(panel, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = nodes.nextNode())) {
    if (!node.data.trim() || node.parentElement.closest("script,style,textarea,.material-symbols-outlined,[translate=no],.leaflet-control-attribution")) continue;
    const old = originalLabels.get(node);
    const source = old && old.result === node.data ? old.source : node.data;
    const result = tamil ? tamilText(source) : source;
    if (result !== node.data) {
      originalLabels.set(node, {source, result});
      node.data = result;
    }
  }
  for (const el of panel.querySelectorAll("[placeholder],[aria-label]")) {
    for (const attr of ["placeholder","aria-label"]) {
      const node = el.getAttributeNode(attr);
      if (!node) continue;
      const old = originalLabels.get(node);
      const source = old && old.result === node.value ? old.source : node.value;
      const result = tamil ? (tamilCopy.get(source) ?? source) : source;
      if (result !== node.value) {
        originalLabels.set(node, {source, result});
        node.value = result;
      }
    }
  }
}
