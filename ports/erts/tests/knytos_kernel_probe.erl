%% SPDX-License-Identifier: Apache-2.0
-module(knytos_kernel_probe).
-export([run/0, boot_ready/1]).

run() ->
    try probe()
    catch Class:Reason:Stack ->
        erlang:display({beam_kernel_failure,Class,Reason,Stack}),
        erlang:halt(abort)
    end.

probe() ->
    process_flag(trap_exit,true),
    Observer = self(),
    {Watch,WatchRef} = spawn_monitor(fun() ->
        receive stop -> ok after 2000 ->
            lists:foreach(fun(P) -> erlang:display({beam_kernel_wait,P,
                process_info(P,[registered_name,status,current_function,messages])}) end,
                processes()),
            erlang:halt(abort)
        end
    end),
    {application,kernel,Props} = knytos_kernel_image:kernel_spec(),
    Env = proplists:get_value(env,Props),
    Kernel = {application,kernel,lists:keyreplace(env,1,Props,{env,
        lists:keystore(logger,1,lists:keystore(logger_level,1,Env,
            {logger_level,none}),{logger,[{handler,default,knytos_erts_logger,#{}}]})})},
    Script = {script,{"Knytos minimal native kernel","1"},
        [{preLoaded,[init,application,kernel,code,file,logger]},
         {kernelProcess,erl_prim_loader,
            {erl_prim_loader,start_embedded,[knytos_kernel_image:files()]}},
         {apply,{erl_prim_loader,set_path,[["/capsule/lib/knytos-1/ebin"]]}},
         {kernelProcess,logger,{logger_server,start_link,[]}},
         {kernelProcess,application_controller,{application_controller,start,[Kernel]}},
         {apply,{application,start_boot,[kernel,permanent]}},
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
    [{kernel,_,"11.0.4"}] = application:which_applications(),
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
    erlang:display({beam_kernel_phase,kernel_started}),
    ok = logger:set_primary_config(level,warning),
    group_leader(whereis(user),self()),
    ok = io:format("beam_kernel_stdout ~B~n",[42]),
    ok = io:format(standard_error,"beam_kernel_stderr ~B~n",[43]),
    {error,enotsup} = io:get_line("input unavailable"),
    ok = logger:warning("beam_kernel_logger ~B",[44]),
    ok = logger:error("beam_kernel_logger_error ~B",[45]),
    Proxy ! {log,warning,"beam_kernel_proxy ~B",[46],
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
    erlang:display({beam_kernel_phase,services_pass}),
    Watch ! stop, down(WatchRef,normal),
    true = is_process_alive(Init),
    true = is_process_alive(Sup),
    erlang:display({knytos_beam_kernel,minimal,1764,boot_pass}),
    erlang:halt(abort).

boot_ready(Observer) ->
    Observer ! {kernel_boot_ready,self()},
    receive {release_kernel_boot,Observer} -> ok
    after 2000 -> error(kernel_boot_release_timeout) end.

down(Ref,Reason) ->
    receive {'DOWN',Ref,process,_Pid,Reason} -> ok
    after 2000 -> error({kernel_down_timeout,Reason}) end.
