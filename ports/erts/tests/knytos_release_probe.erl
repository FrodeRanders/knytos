%% SPDX-License-Identifier: Apache-2.0
-module(knytos_release_probe).
-export([run/0, boot_ready/1, prepare_application/1]).

run() ->
    try probe()
    catch Class:Reason:Stack ->
        erlang:display({beam_release_failure,Class,Reason,Stack}),
        erlang:halt(abort)
    end.

probe() ->
    process_flag(trap_exit,true),
    Observer = self(),
    {Watch,WatchRef} = spawn_monitor(fun() ->
        receive stop -> ok after 2000 ->
            lists:foreach(fun(P) -> erlang:display({beam_release_wait,P,
                process_info(P,[registered_name,status,current_function,messages])}) end,
                processes()),
            erlang:halt(abort)
        end
    end),
    {application,kernel,Props} = knytos_release_image:kernel_spec(),
    Env = proplists:get_value(env,Props),
    Kernel = {application,kernel,lists:keyreplace(env,1,Props,{env,
        lists:keystore(logger,1,lists:keystore(logger_level,1,Env,
            {logger_level,none}),{logger,[{handler,default,knytos_erts_logger,#{}}]})})},
    Script = {script,{"Knytos headless application release","1"},
        [{preLoaded,[init,application,kernel,code,file,logger]},
         {kernelProcess,erl_prim_loader,
            {erl_prim_loader,start_embedded,[knytos_release_image:files()]}},
         {apply,{erl_prim_loader,set_path,[["/capsule/lib/knytos-1/ebin",
              "/capsule/lib/stdlib-8.1.1/ebin","/capsule/lib/kernel-11.0.4/ebin"]]}},
         {kernelProcess,logger,{logger_server,start_link,[]}},
         {kernelProcess,application_controller,{application_controller,start,[Kernel]}},
         {apply,{application,start_boot,[kernel,permanent]}},
         {apply,{?MODULE,prepare_application,[Observer]}},
         {apply,{application,load,[stdlib]}},
         {apply,{application,start_boot,[stdlib,permanent]}},

         {apply,{application,start_boot,[knytos_application_demo,temporary]}},
         {apply,{?MODULE,boot_ready,[Observer]}},{progress,started}]},
    Init = spawn_link(fun() ->
        group_leader(self(),self()),
        init:boot_embedded([<<"-mode">>,<<"minimal">>,<<"-nostick">>,
            <<"-root">>,<<"/capsule">>,<<"-cache_boot_paths">>,<<"false">>],Script,Observer)
    end),
    receive {init_registered,Init} -> ok after 2000 -> error(kernel_init_timeout) end,
    Boot = receive {kernel_boot_ready,P} -> P after 2000 -> error(kernel_boot_timeout) end,
    BootRef = monitor(process,Boot),
    ok = init:notify_when_started(self()),
    Boot ! {release_kernel_boot,Observer},
    ok = init:wait_until_started(),
    down(BootRef,normal),
    {started,started} = init:get_status(),
    [{kernel,_,"11.0.4"},{knytos_application_demo,_,"1.0"},{stdlib,_,"8.1.1"}] =
        lists:sort(application:which_applications()),
    "/capsule/lib/knytos-1/ebin/knytos_application_demo.beam" =
        code:which(knytos_application_demo),
    "/capsule/lib/knytos-1/ebin/knytos_application_counter.beam" =
        code:which(knytos_application_counter),
    Sup = whereis(kernel_sup), true = is_pid(Sup),
    Children = supervisor:which_children(Sup),
    [code_server,erl_signal_server,file_server_2,kernel_config,kernel_refc,
     kernel_safe_sup,logger_sup,on_load,standard_error,user] =
        lists:sort([Id || {Id,_,_,_} <- Children]),
    lists:foreach(fun(Id) ->
        {Id,Pid,_,_} = lists:keyfind(Id,1,Children), true = is_pid(Pid)
    end,[code_server,standard_error,file_server_2,erl_signal_server,user,
        logger_sup,kernel_config,kernel_refc,kernel_safe_sup]),
    [erl_signal_handler] = gen_event:which_handlers(erl_signal_server),
    Proxy = whereis(logger_proxy), true = is_pid(Proxy),
    Proxy = erlang:system_info(system_logger),
    true = is_pid(whereis(logger_handler_watcher)),
    erlang:display({beam_release_phase,kernel_started}),
    ok = logger:set_primary_config(level,warning),
    group_leader(whereis(user),self()),
    ok = io:format("beam_release_stdout ~B~n",[42]),
    ok = io:format(standard_error,"beam_release_stderr ~B~n",[43]),
    {error,enotsup} = io:get_line("input unavailable"),
    ok = logger:warning("beam_release_logger ~B",[44]),
    ok = logger:error("beam_release_logger_error ~B",[45]),
    Proxy ! {log,warning,"beam_release_proxy ~B",[46],
             #{pid => self(),gl => group_leader(),time => erlang:system_time(microsecond)}},
    {logger_proxy,Proxy,_} = logger_olp:get_ref(Proxy),
    {ok,#{module := knytos_erts_logger,formatter := NativeFormat}} =
        logger:get_handler_config(default),
    {error,_} = logger:set_handler_config(default,formatter,{logger_formatter,#{}}),
    {ok,#{formatter := NativeFormat}} = logger:get_handler_config(default),
    {error,enotsup} = io:setopts([{log,all}]),
    {ok,<<0,1,2,3,_/binary>>} = file:read_file("/capsule/data.bin"),
    {ok,Fd} = file:open("/capsule/config/sys.config",[read,binary]),
    FileRef = monitor(process,Fd),
    {ok,<<"%% Knytos",_/binary>>} = file:read(Fd,20),
    ok = file:close(Fd),
    down(FileRef,normal),
    false = code:is_loaded(knytos_code_payload),
    {module,knytos_code_payload} = code:load_file(knytos_code_payload),
    {from_code_path,42,1764} = knytos_code_payload:value(42),
    cycle(41),
    ok = application:set_env(knytos_application_demo,initial,73),
    ok = application:start(knytos_application_demo),
    cycle(73),
    ok = application:unload(knytos_application_demo),
    undefined = application:get_env(knytos_application_demo,initial),
    ok = application:load(knytos_application_demo),
    {ok,41} = application:get_env(knytos_application_demo,initial),
    undefined = application:get_env(knytos_application_demo,observer),
    ok = application:unload(knytos_application_demo),
    [{kernel,_,"11.0.4"},{stdlib,_,"8.1.1"}] = lists:sort(application:which_applications()),
    {error,{"no such file or directory","knytos_missing.app"}} =
        application:load(knytos_missing),
    undefined = application_controller:get_master(knytos_missing),
    false = lists:keymember(knytos_missing,1,application:loaded_applications()),
    true = is_process_alive(whereis(application_controller)),
    erlang:display({beam_release_phase,services_pass}),
    Watch ! stop, down(WatchRef,normal),
    true = is_process_alive(Init),
    true = is_process_alive(Sup),
    erlang:display({knytos_beam_release,2,200,10214,applications_pass}),
    erlang:halt(abort).

prepare_application(Observer) ->
    false = code:is_loaded(knytos_application_demo),
    false = code:is_loaded(knytos_application_counter),
    ok = application:load(knytos_application_demo),
    {error,{not_started,stdlib}} = application:start(knytos_application_demo),
    undefined = application_controller:get_master(knytos_application_demo),
    undefined = whereis(knytos_application_sup),
    undefined = whereis(knytos_application_counter),
    false = code:is_loaded(knytos_application_demo),
    false = code:is_loaded(knytos_application_counter),
    ok = application:set_env(knytos_application_demo,observer,Observer).

boot_ready(Observer) ->
    Observer ! {kernel_boot_ready,self()},
    receive {release_kernel_boot,Observer} -> ok
    after 2000 -> error(kernel_boot_release_timeout) end.

down(Ref,Reason) ->
    receive {'DOWN',Ref,process,_Pid,Reason} -> ok
    after 2000 -> error({kernel_down_timeout,Reason}) end.

cycle(Initial) ->
    {error, {already_started, knytos_application_demo}} = application:start(knytos_application_demo),
    receive {application_callback, start, Initial, Sup} ->
        Sup = whereis(knytos_application_sup)
    after 2000 -> error(application_start_callback_timeout)
    end,
    {Server, Timer} = receive {application_counter_ready, Pid, Initial, T} -> {Pid, T}
                      after 2000 -> error(application_counter_timeout) end,
    {ok, knytos_application_demo} = application:get_application(Server),
    Master = application_controller:get_master(knytos_application_demo),
    true = is_pid(Master),
    Expected = Initial + 5050,
    Expected = calls(Server, 100),
    true = lists:keymember(knytos_application_demo, 1, application:which_applications()),
    WorkerRef = monitor(process, Server),
    SupRef = monitor(process, whereis(knytos_application_sup)),
    MasterRef = monitor(process, Master),
    ok = application:stop(knytos_application_demo),
    receive {application_callback, prep_stop, Initial} -> ok
    after 2000 -> error(application_prep_stop_timeout) end,
    receive {application_counter_terminated, Server, Expected} -> ok
    after 2000 -> error(application_worker_terminate_timeout) end,
    receive {application_callback, stop, Initial} -> ok
    after 2000 -> error(application_stop_callback_timeout) end,
    down(WorkerRef, shutdown),
    down(SupRef, shutdown),
    down(MasterRef, normal),
    false = erlang:read_timer(Timer),
    undefined = application_controller:get_master(knytos_application_demo),
    {error, {not_started, knytos_application_demo}} = application:stop(knytos_application_demo),
    ok = logger:warning("beam_release_cycle ~B ~B",[Initial,Expected]),
    erlang:display({beam_release_phase, cycle_pass, Initial, Expected}).

calls(Server,0) -> gen_server:call(Server,get,2000);
calls(Server,N) ->
    _ = gen_server:call(Server,{add,N},2000),
    calls(Server,N-1).
