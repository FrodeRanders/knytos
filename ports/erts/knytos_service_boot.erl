%% SPDX-License-Identifier: Apache-2.0
-module(knytos_service_boot).
-export([run/0, boot_ready/1, start_application/1]).

run() ->
    try boot()
    catch Class:Reason:Stack ->
        erlang:display({knytos_beam_service_failed,Class,Reason,Stack}),
        erlang:halt(abort)
    end.

boot() ->
    process_flag(trap_exit,true),
    Parent = self(),
    Timeout = knytos_service_image:boot_timeout(),
    Deadline = erlang:monotonic_time(millisecond) + Timeout,
    {Watch,WatchRef} = spawn_monitor(fun() ->
        Remaining = max(0,Deadline-erlang:monotonic_time(millisecond)),
        receive stop -> ok after Remaining ->
            erlang:display({knytos_beam_service_failed,boot_timeout}),
            erlang:halt(abort)
        end
    end),
    {application,kernel,Props} = knytos_service_image:kernel_spec(),
    Env = proplists:get_value(env,Props),
    Kernel = {application,kernel,lists:keyreplace(env,1,Props,{env,
        lists:keystore(logger,1,lists:keystore(logger_level,1,Env,
            {logger_level,none}),{logger,[{handler,default,knytos_erts_logger,#{}}]})})},
    App = knytos_service_image:application(),
    Applications = knytos_service_image:applications(),
    Start = [{apply,{?MODULE,start_application,[A]}} || {A,_,_} <- Applications],
    Script = {script,{"Knytos native application","1"},
        [{preLoaded,[init,application,kernel,code,file,logger]},
         {kernelProcess,erl_prim_loader,
            {erl_prim_loader,start_embedded,[knytos_service_image:files()]}},
         {apply,{erl_prim_loader,set_path,[knytos_service_image:paths()]}},
         {kernelProcess,logger,{logger_server,start_link,[]}},
         {kernelProcess,application_controller,{application_controller,start,[Kernel]}},
         {apply,{application,start_boot,[kernel,permanent]}},
         {apply,{application,load,[stdlib]}},
         {apply,{application,start_boot,[stdlib,permanent]}},
         {apply,{logger,set_primary_config,[level,warning]}}] ++ Start ++ [
         {apply,{?MODULE,boot_ready,[Parent]}},{progress,started}]},
    Init = spawn_link(fun() ->
        group_leader(self(),self()),
        init:boot_embedded([<<"-mode">>,<<"minimal">>,<<"-nostick">>,
            <<"-root">>,<<"/capsule">>,<<"-cache_boot_paths">>,<<"false">>],Script,Parent)
    end),
    receive {init_registered,Init} -> ok end,
    InitRef = monitor(process,Init),
    Boot = receive {native_application_boot_ready,P} -> P end,
    BootRef = monitor(process,Boot),
    ok = init:notify_when_started(self()),
    Boot ! {release_native_application_boot,Parent},
    ok = init:wait_until_started(),
    receive {'DOWN',BootRef,process,Boot,normal} -> ok end,
    {started,started} = init:get_status(),
    Running = application:which_applications(),
    Masters = lists:append([begin
        true = lists:keymember(A,1,Running),
        case Kind of
            library ->
                undefined = application_controller:get_master(A),
                {ok,[]} = application:get_key(A,mod),
                [];
            {callback,Callback} ->
                Master = application_controller:get_master(A), true = is_pid(Master),
                Ref = monitor(process,Master),
                true = is_process_alive(Master),
                Path = Directory ++ "/" ++ atom_to_list(Callback) ++ ".beam",
                Path = code:which(Callback),
                [{Ref,A,Master}]
        end
    end || {A,Kind,Directory} <- Applications]),
    true = is_process_alive(whereis(kernel_sup)),
    true = is_process_alive(Init),
    case erlang:monotonic_time(millisecond) =< Deadline of
        true -> ok;
        false -> error(boot_timeout)
    end,
    Watch ! stop,
    receive {'DOWN',WatchRef,process,Watch,normal} -> ok
    after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(boot_timeout)
    end,
    case erlang:monotonic_time(millisecond) =< Deadline of
        true -> ok;
        false -> error(boot_timeout)
    end,
    erlang:display({knytos_beam_service,App,started}),
    %% Retain the complete running VM graph. Only exact critical-process
    %% termination wakes this root; no timer polling or synthetic shutdown ack.
    receive
        {'DOWN',InitRef,process,Init,Reason} -> error({init_terminated,Reason});
        {'DOWN',Ref,process,Master,Reason} ->
            {Ref,FailedApp,Master} = lists:keyfind(Ref,1,Masters),
            error({application_terminated,FailedApp,Reason})
    end.

boot_ready(Parent) ->
    Parent ! {native_application_boot_ready,self()},
    receive {release_native_application_boot,Parent} -> ok end.

start_application(App) ->
    case application:load(App) of
        ok -> ok;
        LoadError -> application_failed(load,App,LoadError)
    end,
    case application:start_boot(App,temporary) of
        ok -> ok;
        StartError -> application_failed(start,App,StartError)
    end.

application_failed(Phase,App,Reason) ->
    erlang:display({knytos_beam_service_failed,application,Phase,App,Reason}),
    erlang:halt(abort).
