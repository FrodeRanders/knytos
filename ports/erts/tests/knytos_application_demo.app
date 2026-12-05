{application,knytos_application_demo,
 [{description,"Signed native OTP application"},
  {vsn,"1.0"},
  {modules,[knytos_application_demo,knytos_application_counter]},
  {registered,[knytos_application_sup,knytos_application_counter]},
  {applications,[kernel,stdlib]},
  {mod,{knytos_application_demo,[]}},
  {env,[{initial,41}]}]}.
