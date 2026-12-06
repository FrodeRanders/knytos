{application,load_service,
 [{description,"Nonempty on-load callback service"},
  {vsn,"1.0"},
  {modules,[load_service,load_ready,load_reject]},
  {registered,[load_service]},
  {applications,[kernel,stdlib]},
  {mod,{load_service,[]}}]}.
